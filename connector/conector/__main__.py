"""Janela do conector. Uso: python -m conector [endereço do painel]"""
import platform
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import keyring
from keyring.errors import KeyringError

from .broker import BrokerError, CodeRequired, LoginRejected, UnexpectedFormat, confirm_code, login, send_code
from .panel import Panel, PanelError, Revoked
from .worker import Worker

SERVICE = "painel-financeiro-conector"
BG, CARD, LINE, TEXT, MUTED, AMBER = "#09090B", "#18181B", "#27272A", "#FAFAFA", "#A1A1AA", "#F59E0B"


# Só o token do painel e a sessão da corretora são guardados, no cofre do sistema operacional
# (Gerenciador de Credenciais no Windows, Keychain no macOS). A senha nunca é guardada.
def load(key: str) -> str | None:
    try:
        return keyring.get_password(SERVICE, key)
    except KeyringError:
        return None


def store(key: str, value: str | None) -> None:
    try:
        if value is None:
            keyring.delete_password(SERVICE, key)
        else:
            keyring.set_password(SERVICE, key, value)
    except KeyringError:
        pass


def server_url() -> str:
    if len(sys.argv) > 1:
        return sys.argv[1]
    file = Path(__file__).resolve().parent.parent / "servidor.txt"
    return file.read_text(encoding="utf-8").strip() if file.exists() else "http://localhost:8000"


class App:
    def __init__(self, root: tk.Tk):
        self.root, self.events, self.worker = root, queue.Queue(), None
        self.waiting_login = False
        self.url = server_url()
        self.panel = Panel(self.url, load(f"token:{self.url}"))
        root.title("Conector IQ Option")
        root.configure(bg=BG)
        root.geometry("420x470")
        root.resizable(False, False)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 15))
        style.configure("TEntry", fieldbackground=CARD, foreground=TEXT, insertcolor=TEXT,
                        bordercolor=LINE, padding=7)
        style.configure("TButton", background=AMBER, foreground="#09090B", borderwidth=0,
                        font=("Segoe UI Semibold", 10), padding=9)
        style.map("TButton", background=[("disabled", LINE), ("active", "#FBBF24")])
        style.configure("Ghost.TButton", background=CARD, foreground=TEXT)
        style.map("Ghost.TButton", background=[("active", LINE)])
        self.body = ttk.Frame(root, padding=24)
        self.body.pack(fill="both", expand=True)
        self.status = tk.StringVar()
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.after(150, self.pump)
        root.after(500, self.beat)
        if not self.panel.token:
            self.show_pairing()
        elif load(f"sessao:{self.url}"):
            self.start(load(f"sessao:{self.url}"))
        else:
            self.show_login()

    # ---------- utilidades ----------
    def screen(self, title: str, text: str) -> None:
        for w in self.body.winfo_children():
            w.destroy()
        self.status.set("")
        ttk.Label(self.body, text=title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.body, text=text, style="Muted.TLabel", wraplength=370).pack(anchor="w", pady=(4, 14))

    def field(self, label: str, secret: bool = False) -> ttk.Entry:
        ttk.Label(self.body, text=label).pack(anchor="w")
        e = ttk.Entry(self.body, show="•" if secret else "")
        e.pack(fill="x", pady=(3, 10))
        return e

    def button(self, label: str, action, ghost: bool = False) -> ttk.Button:
        b = ttk.Button(self.body, text=label, command=action, style="Ghost.TButton" if ghost else "TButton")
        b.pack(fill="x", pady=4)
        return b

    def footer(self) -> None:
        ttk.Label(self.body, textvariable=self.status, style="Muted.TLabel", wraplength=370).pack(
            anchor="w", pady=10)

    def background(self, work, done, button: ttk.Button) -> None:
        """Executa fora da interface e devolve o resultado pela fila."""
        button.state(["disabled"])
        self.status.set("Aguarde…")

        def run():
            try:
                self.events.put((done, work()))
            except CodeRequired as exc:
                self.events.put((self.ask_code, exc.token))
            except (PanelError, LoginRejected, BrokerError) as exc:
                self.events.put((self.failed, (button, str(exc))))
            except Revoked:
                self.events.put((lambda _: self.show_pairing(), None))
            except UnexpectedFormat:
                self.events.put((self.failed, (button, "A IQ Option respondeu em formato desconhecido.")))
        threading.Thread(target=run, daemon=True).start()

    def failed(self, args) -> None:
        button, message = args
        if button.winfo_exists():
            button.state(["!disabled"])
        self.status.set(message)

    def pump(self) -> None:
        while not self.events.empty():
            handler, value = self.events.get()
            handler(value)
        self.root.after(150, self.pump)

    def beat(self) -> None:
        """Enquanto espera o login, avisa ao painel que o conector está aberto."""
        if self.waiting_login:
            def send():
                try:
                    self.panel.heartbeat("waiting_login")
                except PanelError:
                    pass
                except Revoked:
                    self.events.put((self.on_status, ("revoked", "O painel desvinculou este conector.")))
            threading.Thread(target=send, daemon=True).start()
        self.root.after(45_000, self.beat)

    # ---------- telas ----------
    def show_pairing(self) -> None:
        self.waiting_login = False
        store(f"token:{self.url}", None)
        self.panel.token = None
        self.screen("Vincular ao painel", f"No painel ({self.url}), abra “Conexão IQ Option”, gere o "
                                          "código de pareamento e digite aqui.")
        code = self.field("Código de pareamento")
        code.focus()

        def done(token):
            store(f"token:{self.url}", token)
            self.show_login()
        b = self.button("Vincular", lambda: self.background(
            lambda c=code.get(): self.panel.pair(c, platform.node() or "Computador"), done, b))
        self.footer()

    def show_login(self, message: str = "") -> None:
        self.waiting_login = True
        self.screen("Entrar na IQ Option",
                    "O login é feito deste computador direto com a IQ Option. Sua senha não é guardada "
                    "nem enviada ao painel. Acesso somente leitura, apenas à conta real.")
        email = self.field("E-mail da IQ Option")
        password = self.field("Senha da IQ Option", secret=True)
        email.focus()

        def submit():
            self._credentials = (email.get().strip(), password.get())
            if not all(self._credentials):
                return self.status.set("Preencha e-mail e senha.")
            password.delete(0, "end")
            self.background(lambda: login(*self._credentials), self.logged_in, b)
        b = self.button("Entrar", submit)
        ttk.Label(self.body, style="Muted.TLabel", wraplength=370, text=(
            "A IQ Option não oferece API oficial. Este conector usa a mesma interface do site e pode "
            "deixar de funcionar. Confira se os termos da corretora permitem o uso na sua conta.")
        ).pack(anchor="w", pady=(8, 0))
        self.footer()
        self.status.set(message)

    def ask_code(self, token: str) -> None:
        self.screen("Verificação em duas etapas", "Peça o código à IQ Option e digite quando chegar.")
        code = self.field("Código recebido")
        state = {"token": token}

        def sent(new_token):
            state["token"] = new_token
            ask.state(["!disabled"])
            self.status.set("Código enviado pela IQ Option.")
        ask = self.button("Enviar código por SMS", lambda: self.background(
            lambda: send_code(state["token"]), sent, ask), ghost=True)
        ok = self.button("Confirmar", lambda: self.background(
            lambda c=code.get(): login(*self._credentials, token=confirm_code(state["token"], c)),
            self.logged_in, ok))
        self.button("Cancelar", self.show_login, ghost=True)
        self.footer()

    def logged_in(self, ssid: str) -> None:
        self._credentials = None
        store(f"sessao:{self.url}", ssid)
        self.start(ssid)

    def start(self, ssid: str) -> None:
        self.waiting_login = False
        self.screen("Conector ativo", "Deixe esta janela aberta (pode minimizar). Suas operações são "
                                      "enviadas ao painel automaticamente, a cada minuto.")
        self.button("Sincronizar agora", lambda: self.worker.sync_now())
        self.button("Sair da IQ Option", self.logout, ghost=True)
        self.footer()
        self.worker = Worker(self.panel, ssid, lambda kind, text: self.events.put(
            (self.on_status, (kind, text))))
        self.worker.start()

    def on_status(self, args) -> None:
        kind, text = args
        if kind == "expired":
            store(f"sessao:{self.url}", None)
            self.show_login(text)
        elif kind == "revoked":
            self.show_pairing()
            self.status.set(text)
        else:
            self.status.set(text)

    def logout(self) -> None:
        self.worker.stop()
        store(f"sessao:{self.url}", None)
        self.show_login()

    def quit(self) -> None:
        if self.worker and self.worker.is_alive():
            self.worker.stop()
            self.worker.join(3)
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    App(window)
    window.mainloop()
