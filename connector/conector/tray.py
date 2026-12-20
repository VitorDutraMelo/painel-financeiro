"""Ícone na bandeja do Windows. Sem suporte, o conector segue como janela comum."""
import sys
from collections.abc import Callable


def image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 63, 63), 16, fill="#F59E0B")
    d.line([(16, 42), (26, 30), (34, 36), (48, 18)], fill="#09090B", width=6, joint="curve")
    return img


class Tray:
    def __init__(self, on_open: Callable[[], None], on_sync: Callable[[], None], on_quit: Callable[[], None],
                 extra: tuple = (), name: str = "Conector IQ Option"):
        """extra: (texto, ação, função que diz se está marcado ou None)."""
        import pystray
        item = pystray.MenuItem
        self._name = self._text = name

        def act(action):  # a pystray só aceita ações com até dois parâmetros
            return lambda: action()
        self._icon = pystray.Icon("conector-iqoption", image(), self._text, pystray.Menu(
            item(lambda _: self._text, None, enabled=False),
            item("Abrir", lambda: on_open(), default=True),
            item("Sincronizar agora", lambda: on_sync()),
            *(item(label, act(action), checked=mark and (lambda _, m=mark: m()))
              for label, action, mark in extra),
            item("Sair", lambda: on_quit())))
        self._icon.run_detached()

    def status(self, text: str) -> None:
        self._text = text[:100]
        self._icon.title = f"{self._name}\n{self._text}"[:127]
        self._icon.update_menu()

    def notify(self, text: str) -> None:
        self._icon.notify(text[:200], self._name)

    def close(self) -> None:
        self._icon.stop()


def create(*actions: Callable[[], None], **options) -> Tray | None:
    if sys.platform != "win32":
        return None
    try:
        return Tray(*actions, **options)
    except Exception:  # biblioteca ausente ou bloqueada: a janela continua funcionando
        return None
