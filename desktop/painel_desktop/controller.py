"""Vínculo, login e sincronização, sem interface. Usa o conector como ele é."""
import platform
import threading
from collections.abc import Callable

from conector.broker import (
    BrokerError,
    CodeRequired,
    LoginRejected,
    UnexpectedFormat,
    confirm_code,
    login,
    send_code,
)
from conector.panel import Panel, PanelError, Revoked
from conector.vault import NO_VAULT, load, store
from conector.worker import Worker


class Controller:
    def __init__(self, url: str, notify: Callable[[str, str], None] = lambda kind, text: None):
        self.panel = Panel(url)
        self.url, self.notify = self.panel.url, notify
        self.panel.token = load(f"token:{self.url}")
        self.worker, self.status, self.busy = None, "", False
        self.screen = "login" if self.panel.token else "pairing"
        self.ready = False  # vira True quando este programa é o único conector aberto
        self._credentials = self._code_token = None
        self._lock = threading.RLock()

    def activate(self) -> None:
        """Assume a sincronização. Chamado uma vez, com a trava do conector em mãos."""
        self.ready, self.status = True, ""
        ssid = load(f"sessao:{self.url}")
        if self.panel.token and ssid:
            self._start(ssid)

    def active(self) -> bool:
        return bool(self.worker and self.worker.is_alive())

    def state(self) -> dict:
        return {"screen": self.screen if self.ready else "blocked", "status": self.status, "busy": self.busy}

    # ---------- ações ----------
    def _do(self, work: Callable[[], None]) -> None:
        with self._lock:
            if self.busy or not self.ready:
                return
            self.busy, self.status = True, "Aguarde…"
        message = ""
        try:
            message = work() or ""
        except CodeRequired as exc:
            self._code_token, self.screen = exc.token, "code"
        except (PanelError, LoginRejected, BrokerError) as exc:
            message = str(exc)
        except Revoked:
            self._unlink()
            message = "O vínculo com o painel não vale mais. Conecte de novo pelo painel."
        except UnexpectedFormat:
            message = "A IQ Option respondeu em formato desconhecido."
        finally:
            self.busy = False
            if not self.active() or message:
                self.status = message

    def pair(self, code: str) -> None:
        def work():
            token = Panel(self.url).pair(code, platform.node() or "Computador")
            # Vínculo novo pode ser de outra pessoa: a sessão anterior da corretora não passa para ela.
            self._stop()
            self._unlink()
            self.panel.token, self.screen = token, "login"
            return None if store(f"token:{self.url}", token) else NO_VAULT
        self._do(work)

    def login(self, email: str, password: str) -> None:
        if not email.strip() or not password:
            self.status = "Preencha e-mail e senha."
            return
        self._credentials = (email.strip(), password)
        self._do(lambda: self._logged_in(login(*self._credentials)))
        if self.screen != "code":
            self._credentials = None

    def send_code(self) -> None:
        def work():
            self._code_token = send_code(self._code_token)
            return "Código enviado pela IQ Option."
        self._do(work)

    def confirm(self, code: str) -> None:
        if self._credentials:
            self._do(lambda: self._logged_in(login(
                *self._credentials, token=confirm_code(self._code_token, code))))

    def cancel(self) -> None:
        self._credentials = self._code_token = None
        self.screen, self.status = "login", ""

    def sync_now(self) -> None:
        if self.active():
            self.worker.sync_now()

    def logout(self) -> None:
        self._stop()
        store(f"sessao:{self.url}", None)
        self.cancel()

    def beat(self) -> None:
        """Enquanto espera o login, avisa ao painel que o aplicativo está aberto."""
        if not self.ready or not self.panel.token or self.active():
            return
        try:
            self.panel.heartbeat("waiting_login")
        except PanelError:
            pass
        except Revoked:
            self._unlink()
            self.status = "O painel desvinculou este computador."

    def close(self) -> None:
        self._stop(wait=3)

    # ---------- interno ----------
    def _logged_in(self, ssid: str) -> str | None:
        self._credentials = self._code_token = None
        saved = store(f"sessao:{self.url}", ssid)
        self._start(ssid)
        return None if saved else NO_VAULT

    def _start(self, ssid: str) -> None:
        self.screen, self.status = "active", "Conectando à IQ Option…"
        worker = Worker(self.panel, ssid, lambda kind, text: self._on_status(worker, kind, text))
        self.worker = worker
        worker.start()

    def _stop(self, wait: float = 0) -> None:
        worker, self.worker = self.worker, None
        if worker and worker.is_alive():
            worker.stop()
            worker.join(wait)

    def _unlink(self) -> None:
        store(f"token:{self.url}", None)
        store(f"sessao:{self.url}", None)
        self.panel.token, self.screen = None, "pairing"

    def _on_status(self, worker: Worker, kind: str, text: str) -> None:
        if worker is not self.worker:
            return  # sobra de uma conexão já encerrada
        if kind == "expired":
            store(f"sessao:{self.url}", None)
            self.screen = "login"
        elif kind == "revoked":
            self._unlink()
            text = "O painel desvinculou este computador."
        self.status = text
        self.notify(kind, text)


def forget(url: str) -> None:
    store(f"token:{url}", None)
    store(f"sessao:{url}", None)
