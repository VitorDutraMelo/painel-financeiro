"""Uso: pythonw -m painel_desktop [endereço do painel] [--minimizado | --limpar]"""
import os
import sys
import threading
import time
from pathlib import Path

import webview
from conector import tray
from conector.instance import Instance
from conector.panel import check_url

from . import PANEL_URL, VERSION, updates, windows
from .controller import Controller, forget

DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Painel Financeiro"
CHECK_EVERY = 12 * 3600


class PanelApi:
    """Tudo o que a página do painel pode pedir ao aplicativo. Nada aqui lê dados ou credenciais."""

    def __init__(self, app: "App"):
        self._app = app

    def vinculado(self) -> bool:
        return self._app.trusted_page() and bool(self._app.controller.panel.token)

    def conectar(self, code: str | None = None) -> None:
        if self._app.trusted_page():
            self._app.connector.show()
            if code:
                self._app.controller.pair(str(code))


class ConnectorApi:
    """Ações da janela local de conexão. A senha vai dela direto para a IQ Option."""

    def __init__(self, app: "App"):
        self._app = app

    def estado(self) -> dict:
        app = self._app
        return app.controller.state() | {"version": VERSION, "autostart": windows.autostart(),
                                         "update": app.update and app.update["version"],
                                         "update_status": app.update_status}

    def entrar(self, email: str, password: str) -> None:
        self._app.controller.login(email, password)

    def pedir_codigo(self) -> None:
        self._app.controller.send_code()

    def confirmar(self, code: str) -> None:
        self._app.controller.confirm(code)

    def cancelar(self) -> None:
        self._app.controller.cancel()

    def sincronizar(self) -> None:
        self._app.controller.sync_now()

    def sair_corretora(self) -> None:
        self._app.controller.logout()

    def abrir_painel(self) -> None:
        self._app.show()

    def iniciar_com_windows(self, on: bool) -> None:
        windows.set_autostart(bool(on))

    def verificar(self) -> None:
        self._app.check_updates()

    def atualizar(self) -> None:
        self._app.install_update()


class App:
    def __init__(self, url: str, instance: Instance, minimized: bool):
        self.url, self.instance, self.quitting, self.told_background = url, instance, False, False
        self.update, self.update_status = None, ""
        self.controller = Controller(url, self.on_status)
        self.lock = Instance()  # a mesma trava do conector avulso: nunca dois sincronizando
        self.window = webview.create_window(
            "Painel Financeiro", url, js_api=PanelApi(self), width=1280, height=860, min_size=(380, 560),
            background_color="#09090B", text_select=True, zoomable=True, hidden=minimized)
        self.connector = webview.create_window(
            "Conexão IQ Option",
            html=(Path(__file__).parent / "conexao.html").read_text(encoding="utf-8"),
            js_api=ConnectorApi(self), width=440, height=660, resizable=False, background_color="#09090B",
            hidden=True)
        self.window.events.closing += self.on_close
        self.connector.events.closing += self.on_close_connector
        extra = (
            ("Conexão IQ Option", self.connector.show, None),
            ("Iniciar com o Windows", lambda: windows.set_autostart(not windows.autostart()),
             windows.autostart),
            ("Verificar atualizações", self.check_from_tray, None))
        self.tray = tray.create(self.show, self.controller.sync_now, self.quit, name="Painel Financeiro",
                                extra=extra)

    def trusted_page(self) -> bool:
        current = self.window.get_current_url() or ""
        return current == self.url or current.startswith(self.url + "/")

    # ---------- janelas ----------
    def show(self) -> None:
        self.window.show()
        self.window.restore()

    def on_close(self) -> bool:
        if self.quitting:
            return True
        if not self.tray or not self.controller.active():
            threading.Thread(target=self.quit, daemon=True).start()
            return False
        self.window.hide()
        if not self.told_background:
            self.told_background = True
            self.tray.notify("Continuo sincronizando aqui na bandeja. Para encerrar, use Sair no ícone.")
        return False

    def on_close_connector(self) -> bool:
        if not self.quitting:
            self.connector.hide()
        return self.quitting

    def on_status(self, kind: str, text: str) -> None:
        if self.tray:
            self.tray.status(text)
            if kind in ("expired", "revoked"):
                self.tray.notify(f"{text} Abra “Conexão IQ Option” no menu do ícone.")

    def quit(self) -> None:
        if self.quitting:
            return
        self.quitting = True
        self.controller.close()
        if self.tray:
            self.tray.close()
        self.connector.destroy()
        self.window.destroy()

    # ---------- atualizações ----------
    def check_updates(self) -> None:
        try:
            self.update = updates.check(self.url)
            self.update_status = "" if self.update else "Você já tem a versão mais recente."
        except updates.UpdateError as exc:
            self.update_status = str(exc)

    def check_from_tray(self) -> None:
        self.check_updates()
        self.connector.show()

    def install_update(self) -> None:
        if not self.update:
            return
        self.update_status = "Baixando a atualização…"
        try:
            updates.install(updates.download(self.url, self.update))
            self.update_status = "Instalando. O aplicativo reabre sozinho."
        except updates.UpdateError as exc:
            self.update_status = str(exc)

    # ---------- segundo plano ----------
    def background(self) -> None:
        for w in (self.window, self.connector):
            w.events.shown.wait(30)
            windows.set_icon(w)
        next_beat = next_check = 0.0
        while not self.quitting:
            if (DATA / "encerrar").exists():  # pedido do instalador
                self.quit()
                return
            if self.instance.asked_to_show():
                self.show()
            if not self.controller.ready:
                if self.lock.first or self.lock.acquire():
                    self.controller.activate()
                else:
                    self.controller.status = ("O conector antigo está aberto. Feche-o em Sair, no ícone ao "
                                              "lado do relógio, e este aplicativo assume a sincronização.")
            elif self.lock.asked_to_show():
                self.connector.show()
            now = time.monotonic()
            if now >= next_beat and self.controller.ready:
                next_beat = now + 45
                threading.Thread(target=self.controller.beat, daemon=True).start()
            if now >= next_check:
                next_check = now + CHECK_EVERY
                threading.Thread(target=self.auto_check, daemon=True).start()
            time.sleep(0.5)

    def auto_check(self) -> None:
        self.check_updates()
        if self.update and self.tray:
            self.tray.notify(f"A versão {self.update['version']} está disponível. Abra “Conexão IQ Option” "
                             "no menu do ícone para atualizar.")
        self.update_status = ""


def main() -> None:
    args = sys.argv[1:]
    url = check_url(next((a for a in args if a.startswith("http")), PANEL_URL))
    if "--limpar" in args:
        return forget(url)
    instance = Instance(DATA)
    if not instance.first:
        return None  # já está aberto: o outro mostra a própria janela
    (DATA / "encerrar").unlink(missing_ok=True)
    windows.identify()
    webview.settings["ALLOW_DOWNLOADS"] = True
    app = App(url, instance, "--minimizado" in args)
    webview.start(app.background, gui="edgechromium", private_mode=False, storage_path=str(DATA / "perfil"))
    return None


if __name__ == "__main__":
    main()
