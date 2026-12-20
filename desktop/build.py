"""Monta o instalador do Windows em desktop/dist. Precisa de uv, Pillow e NSIS (makensis).

python desktop/build.py [--versao X.Y.Z] [--sem-instalador]
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD, DIST = HERE / "build", HERE / "dist"
PYTHON = "3.14.6"
PYTHON_SHA256 = "df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c"
# O limite por arquivo da Cloudflare no plano gratuito.
MAX_SIZE = 25 * 1024 * 1024


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--versao")
    args.add_argument("--sem-instalador", action="store_true")
    opt = args.parse_args()
    for folder in (BUILD, DIST):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()

    # O Python oficial, com a assinatura digital da Python Software Foundation, sem nenhuma alteração.
    package = BUILD / "python.zip"
    urllib.request.urlretrieve(f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip", package)
    if hashlib.sha256(package.read_bytes()).hexdigest() != PYTHON_SHA256:
        sys.exit("O Python baixado não confere com o esperado.")
    with zipfile.ZipFile(package) as z:
        z.extractall(BUILD / "runtime")
    package.unlink()
    pth = next((BUILD / "runtime").glob("python*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\n..\\app\n..\\libs\n", encoding="ascii")

    libs = BUILD / "libs"
    subprocess.run(["uv", "pip", "install", "-q", "--target", str(libs), "--python-platform", "windows",
                    "--python-version", "3.14", "--only-binary", ":all:", "--no-binary", "proxy-tools",
                    "--require-hashes", "--no-deps", "-r", str(HERE / "requirements.txt")], check=True)
    shutil.rmtree(libs / "bin", ignore_errors=True)
    for android in libs.glob("webview/lib/*.jar"):
        android.unlink()

    skip = shutil.ignore_patterns("__pycache__")
    app = BUILD / "app"
    shutil.copytree(ROOT / "connector" / "conector", app / "conector", ignore=skip)
    shutil.copytree(HERE / "painel_desktop", app / "painel_desktop", ignore=skip)
    version_file = app / "painel_desktop" / "versao.txt"
    if opt.versao:
        version_file.write_text(opt.versao, encoding="ascii")
    version = version_file.read_text(encoding="ascii").strip()
    sys.path.insert(0, str(ROOT / "connector"))
    from conector.tray import image
    image().resize((256, 256)).save(app / "painel_desktop" / "painel.ico",
                                    sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    if opt.sem_instalador:
        return print(f"Pronto: {BUILD} ({version})")

    makensis = shutil.which("makensis") or str(
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "NSIS" / "makensis.exe")
    subprocess.run([makensis, "/V2", "/WX", "/INPUTCHARSET", "UTF8", f"/DVERSAO={version}", str(HERE / "instalador.nsi")],
                   check=True)
    setup = DIST / "PainelFinanceiro-Setup.exe"
    data = setup.read_bytes()
    if len(data) > MAX_SIZE:
        sys.exit(f"O instalador tem {len(data)} bytes e passa do limite de publicação.")
    info = {"version": version, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    (DIST / "versao.json").write_text(json.dumps(info), encoding="ascii")
    return print(f"Pronto: {setup} {info}")


if __name__ == "__main__":
    main()
