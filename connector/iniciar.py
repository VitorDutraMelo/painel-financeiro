"""Prepara e abre o conector em qualquer sistema: py iniciar.py (Windows) ou python3 iniciar.py."""
from __future__ import annotations  # precisa abrir também em versões antigas, para avisar

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
# No Windows o Python usado é o próprio instalado, assinado pela Python Software Foundation, e as bibliotecas
# são só código Python. Um ambiente virtual ou DLLs sem assinatura podem ser bloqueados pelo Windows.
LIBS = Path.home() / ".conector-iqoption" / "bibliotecas"
VENV = HERE / ".venv"
BLOCKED = 4551  # ERROR_SYSTEM_INTEGRITY_POLICY_VIOLATION


def say(text: str, problem: bool = False) -> None:
    if sys.stdout:
        print(text, flush=True)
    elif problem and WINDOWS:  # aberto sem terminal, como no início do Windows
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Conector IQ Option", 0x30)


def pip(python: str, *args: str) -> None:
    subprocess.run([python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *args],
                   check=True)


def prepare() -> None:
    wanted = f"{sys.version_info[:2]}\n".encode() + b"".join(
        p.read_bytes() for p in sorted(HERE.glob("requirements*.txt")))
    folder = LIBS if WINDOWS else VENV
    done = folder / "ok"
    if done.exists() and done.read_bytes() == wanted:
        return
    say("Preparando o conector. Isso só acontece na primeira vez...")
    if WINDOWS:
        new = LIBS.with_name("bibliotecas-novas")
        shutil.rmtree(new, ignore_errors=True)
        pure = ("--target", str(new), "--platform", "any", "--only-binary=:all:")
        pip(sys.executable, *pure, "-r", str(HERE / "requirements.txt"))
        pip(sys.executable, *pure, "--no-deps", "-r", str(HERE / "requirements-bandeja.txt"))
        shutil.rmtree(new / "bin", ignore_errors=True)  # atalhos .exe do pip, sem uso aqui
        (new / "ok").write_bytes(wanted)
        if LIBS.exists():  # só troca depois de a versão nova estar completa
            shutil.rmtree(LIBS)
        new.rename(LIBS)
    else:
        if not (VENV / "bin" / "python").exists():
            subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
        pip(str(VENV / "bin" / "python"), "-r", str(HERE / "requirements.txt"))
        done.write_bytes(wanted)


def newer_python() -> int | None:
    """`py` pode abrir um Python antigo mesmo com um novo instalado: procura e usa o novo."""
    for minor in range(20, 10, -1) if WINDOWS else ():
        try:
            if not subprocess.run(["py", f"-3.{minor}", "-c", ""], capture_output=True).returncode:
                script = str(Path(__file__).resolve())
                return subprocess.run(["py", f"-3.{minor}", script, *sys.argv[1:]]).returncode
        except OSError:
            return None
    return None


def launch() -> int:
    if not WINDOWS:
        python = str(VENV / "bin" / "python")
        return subprocess.run([python, "-m", "conector", *sys.argv[1:]], cwd=HERE).returncode
    # Sem janela de terminal; o conector segue na bandeja.
    program = subprocess.Popen(
        [str(Path(sys.executable).with_name("pythonw.exe")), "-m", "conector", *sys.argv[1:]], cwd=HERE,
        env=os.environ | {"PYTHONPATH": str(LIBS), "PYTHONNOUSERSITE": "1"})
    try:
        code = program.wait(4)
    except subprocess.TimeoutExpired:
        code = 0
    say("O conector fechou logo ao abrir. Tente de novo." if code else "Conector aberto.", bool(code))
    return code


def main() -> int:
    if sys.version_info < (3, 11):
        code = newer_python()
        if code is not None:
            return code
        say("Instale o Python 3.11 ou mais novo em https://www.python.org/downloads/ e tente de novo.", True)
        return 1
    try:
        prepare()
        return launch()
    except (OSError, subprocess.CalledProcessError) as exc:
        if getattr(exc, "winerror", None) == BLOCKED:
            say("O Windows bloqueou este Python por não ter assinatura. Instale o oficial, de "
                "https://www.python.org/downloads/, e tente de novo.", True)
        else:
            say("Não foi possível preparar o conector. Verifique sua internet e tente de novo.", True)
        return 1


if __name__ == "__main__":
    code = main()
    if code and WINDOWS and sys.stdin and sys.stdin.isatty():
        try:
            input("Tecle Enter para fechar.")
        except EOFError:
            pass
    sys.exit(code)
