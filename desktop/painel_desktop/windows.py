"""O que é próprio do Windows: início automático, ícone e identidade na barra de tarefas."""
import ctypes
import sys
from pathlib import Path

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "PainelFinanceiro"
ICON = Path(__file__).parent / "painel.ico"


def autostart() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
    except OSError:
        return False


def set_autostart(on: bool) -> None:
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ,
                              f'"{Path(sys.executable).with_name("pythonw.exe")}" -m painel_desktop --minimizado')
        elif autostart():
            winreg.DeleteValue(key, NAME)


def identify() -> None:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PainelFinanceiro.Desktop")


def set_icon(window) -> None:
    if ICON.exists():
        from System import Action
        from System.Drawing import Icon
        form = window.native
        form.Invoke(Action(lambda: setattr(form, "Icon", Icon(str(ICON)))))
