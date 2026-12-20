"""Ponto de entrada na Cloudflare: o mesmo FastAPI de backend/app, dentro de um Durable Object.

Tudo o que está no topo entra na imagem criada na publicação, o que deixa a partida rápida. Ali não
há segredos nem números aleatórios: a configuração real só é lida quando o objeto inicia.
"""
import asyncio
import os
import re
import time

os.environ.update(DATABASE_URL="durable:", API_DOCS="false", TRUSTED_PROXY_HOPS="1",
                  STATIC_DIR="/inexistente", MAX_EXPORT_ROWS="10000",
                  ARGON2_MEMORY_KIB="19456", ARGON2_TIME="3", ARGON2_LANES="1")

import anyio.to_thread
import httpx
from pyodide.ffi import JsException, create_proxy, run_sync, to_js
from workers import DurableObject, Response, WorkerEntrypoint, asgi


async def _same_thread(func, *args, **_):
    return func(*args)


# Não existem threads aqui. As rotas são curtas e o objeto já atende um pedido por vez.
anyio.to_thread.run_sync = _same_thread

import app.main as main
from app import durable, net, vault
from app.brokers import sync
from app.brokers.contract import BrokerError
from app.config import get_settings
from app.db import SessionLocal
from app.routers import connection
from connector_bundle import FILES

connection.connector_files = lambda: FILES
SETTINGS = ("ENV", "APP_URL", "APP_NAME", "REQUIRE_EMAIL_VERIFICATION", "EMAIL_FROM", "BREVO_API_KEY",
            "BREVO_URL", "MAX_ACCOUNTS", "IQOPTION_CLIENT_ID", "IQOPTION_CLIENT_SECRET",
            "BULLEX_CLIENT_ID", "BULLEX_CLIENT_SECRET", "TOKEN_KEY", "BROKER_TEST_URL")


class Rollback(Exception):
    pass


class Storage:
    """SQL e transações do Durable Object no formato esperado por app/durable.py."""

    def __init__(self, storage):
        self._storage, self._lock = storage, asyncio.Lock()

    def execute(self, sql, params):
        cursor = self._storage.sql.exec(sql, *params)
        names = list(cursor.columnNames)
        return names, cursor.raw().toArray()

    def begin(self):
        run_sync(self._begin())

    async def _begin(self):
        await self._lock.acquire()
        ready, outcome = asyncio.Future(), asyncio.Future()

        async def body(*_):
            ready.set_result(None)
            if not await outcome:
                raise Rollback

        async def transaction():
            proxy = create_proxy(body)
            try:
                await self._storage.transaction(proxy)
            except BaseException as exc:
                if not ready.done():
                    ready.set_exception(exc)
                elif outcome.result():  # o commit falhou: quem chamou precisa saber
                    raise
            finally:
                proxy.destroy()

        self._outcome, self._task = outcome, asyncio.ensure_future(transaction())
        try:
            await ready
        except BaseException:
            self._lock.release()
            raise

    def end(self, ok):
        self._outcome.set_result(ok)
        try:
            run_sync(self._task)
        finally:
            self._lock.release()


class FetchTransport(httpx.BaseTransport):
    """httpx sobre o `fetch` da Cloudflare, o único caminho de saída disponível."""

    def handle_request(self, request):
        limit = request.extensions["timeout"]["read"]
        try:
            return run_sync(asyncio.wait_for(self._fetch(request), limit))
        except TimeoutError as exc:
            raise httpx.ReadTimeout("sem resposta", request=request) from exc
        except Exception as exc:
            raise httpx.ReadError(type(exc).__name__, request=request) from exc

    async def _fetch(self, request):
        import js
        skip = ("host", "connection", "content-length", "accept-encoding")
        options = {"method": request.method, "redirect": "manual",
                   "headers": [[k, v] for k, v in request.headers.items() if k not in skip]}
        body = request.read()
        if body:
            options["body"] = body.decode()
        r = await js.fetch(str(request.url), to_js(options, dict_converter=js.Object.fromEntries))
        return httpx.Response(r.status, text=await r.text(), request=request)


net.transport = FetchTransport()


class BrokerSocket:
    """WebSocket de saída, lido como uma fila. Qualquer queda vira BrokerError."""

    def __init__(self, url, headers, timeout):
        self._queue, self._listeners = asyncio.Queue(), {}
        self._ws = self._run(self._open(url, headers), timeout)

    def _run(self, task, timeout):
        try:
            return run_sync(asyncio.wait_for(task, timeout))
        except (TimeoutError, JsException) as exc:
            raise BrokerError(type(exc).__name__) from None

    async def _open(self, url, headers):
        import js
        # O `fetch` da Cloudflare abre a conexão por um endereço http(s) com o cabeçalho Upgrade.
        options = to_js({"headers": {**headers, "Upgrade": "websocket"}},
                        dict_converter=js.Object.fromEntries)
        ws = (await js.fetch(re.sub("^ws", "http", url), options)).webSocket
        if not ws:
            raise BrokerError("conexão recusada")
        for event, handler in (("message", lambda e: self._queue.put_nowait(e.data)),
                               ("close", lambda _: self._queue.put_nowait(None)),
                               ("error", lambda _: self._queue.put_nowait(None))):
            self._listeners[event] = create_proxy(handler)
            ws.addEventListener(event, self._listeners[event])
        ws.accept()
        return ws

    def send(self, text):
        try:
            self._ws.send(text)
        except JsException as exc:
            raise BrokerError("conexão encerrada") from exc

    def recv(self, timeout):
        data = self._run(self._queue.get(), timeout)
        if data is None:
            raise BrokerError("conexão encerrada")
        return data if isinstance(data, str) else ""

    def close(self):
        for event, proxy in self._listeners.items():
            self._ws.removeEventListener(event, proxy)
            proxy.destroy()
        self._listeners = {}
        try:
            self._ws.close(1000)
        except JsException:
            pass


net.websocket = BrokerSocket


class NativeCipher:
    """AES-256-GCM do próprio ambiente (Web Crypto), no mesmo formato de app/vault.py."""

    def encrypt(self, key, nonce, data, owner):
        return run_sync(self._call("encrypt", key, nonce, data, owner))

    def decrypt(self, key, nonce, data, owner):
        try:
            return run_sync(self._call("decrypt", key, nonce, data, owner))
        except JsException:
            raise vault.Locked from None

    async def _call(self, action, key, nonce, data, owner):
        from js import Object, crypto
        native = await crypto.subtle.importKey("raw", to_js(key), "AES-GCM", False, to_js([action]))
        options = to_js({"name": "AES-GCM", "iv": nonce, "additionalData": owner},
                        dict_converter=Object.fromEntries)
        return (await getattr(crypto.subtle, action)(options, native, to_js(data))).to_bytes()


vault.cipher = NativeCipher()


class Painel(DurableObject):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        for name in SETTINGS:
            value = getattr(env, name, None)
            if value is not None:
                os.environ[name] = str(value)
        get_settings.cache_clear()
        get_settings()  # configuração inválida impede a partida
        self._ready, self._start = False, asyncio.Lock()
        sync.wake = lambda: run_sync(self._schedule())

    async def _prepare(self):
        if not self._ready:
            async with self._start:
                if not self._ready:
                    durable.bind(Storage(self.ctx.storage))
                    self._ready = True

    async def fetch(self, request):
        await self._prepare()
        return await asgi.fetch(main.app, request, self.env, self.ctx)

    async def alarm(self, *_):
        """Lê as corretoras autorizadas, mesmo sem ninguém com o painel aberto."""
        await self._prepare()
        try:
            sync.run_due()
        finally:
            await self._schedule()

    async def _schedule(self):
        """Sem nenhuma autorização ativa, não há alarme nem consumo."""
        with SessionLocal() as db:
            due = sync.next_due(db)
        if due:
            # No mínimo 1 segundo: o que não coube neste alarme segue no próximo.
            at = max(due.timestamp(), time.time() + 1)
            await self.ctx.storage.setAlarm(int(at * 1000))


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return Response("", status=404)
