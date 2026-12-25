"""Abertura junto com o Windows, só para este usuário. Fica desligada até ser marcada no menu do ícone."""
import subprocess
import sys
from pathlib import Path

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "ConectorIQOption"


def command() -> str:
    # Passa pelo iniciar.py, que confere o Python e as bibliotecas a cada abertura.
    script = Path(__file__).resolve().parent.parent / "iniciar.py"
    program = Path(sys.executable).with_name("pythonw.exe")
    return subprocess.list2cmdline([str(program), str(script), *sys.argv[1:]])


def enabled() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
    except OSError:
        return False


def toggle() -> None:
    import winreg
    on = not enabled()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
        else:
            winreg.DeleteValue(key, NAME)
