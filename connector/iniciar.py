"""Prepara e abre o conector em qualquer sistema: py iniciar.py (Windows) ou python3 iniciar.py."""
from __future__ import annotations  # precisa abrir também em versões antigas, para avisar

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
BIN = HERE / ".venv" / ("Scripts" if WINDOWS else "bin")
PYTHON = BIN / ("python.exe" if WINDOWS else "python")


def prepare() -> None:
    wanted, done = HERE / "requirements.txt", HERE / ".venv" / "ok"
    if done.exists() and done.read_bytes() == wanted.read_bytes() and PYTHON.exists():
        return
    print("Preparando o conector. Isso só acontece na primeira vez...", flush=True)
    if not PYTHON.exists():
        subprocess.run([sys.executable, "-m", "venv", str(HERE / ".venv")], check=True)
    subprocess.run([str(PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    "-r", str(wanted)], check=True)
    done.write_bytes(wanted.read_bytes())


def newer_python() -> int | None:
    """`py` pode abrir um Python antigo mesmo com um novo instalado: procura e usa o novo."""
    for minor in range(20, 10, -1) if WINDOWS else ():
        try:
            if not subprocess.run(["py", f"-3.{minor}", "-c", ""], capture_output=True).returncode:
                return subprocess.run(["py", f"-3.{minor}", str(Path(__file__).resolve())]).returncode
        except OSError:
            return None
    return None


def main() -> int:
    if sys.version_info < (3, 11):
        code = newer_python()
        if code is not None:
            return code
        print("Instale o Python 3.11 ou mais novo em https://www.python.org/downloads/ e tente de novo.")
        return 1
    try:
        prepare()
    except (OSError, subprocess.CalledProcessError):
        print("Não foi possível preparar o conector. Verifique sua internet e tente de novo.")
        return 1
    if WINDOWS:  # sem janela de terminal; o conector segue na bandeja
        subprocess.Popen([str(BIN / "pythonw.exe"), "-m", "conector"], cwd=HERE)
        print("Conector aberto.")
        return 0
    return subprocess.run([str(PYTHON), "-m", "conector"], cwd=HERE).returncode


if __name__ == "__main__":
    code = main()
    if code and WINDOWS and sys.stdin.isatty():
        try:
            input("Tecle Enter para fechar.")
        except EOFError:
            pass
    sys.exit(code)
