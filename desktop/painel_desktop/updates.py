"""Verificação e instalação de versões novas, sempre a partir do próprio painel e por HTTPS."""
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

import requests
from conector.panel import check_url

from . import VERSION

MAX_SIZE = 60 * 1024 * 1024


class UpdateError(Exception):
    pass


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def check(url: str) -> dict | None:
    """Dados da versão nova, ou None se esta já é a mais recente."""
    try:
        r = requests.get(f"{check_url(url)}/app/versao.json", timeout=20, allow_redirects=False)
        info = r.json() if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        info = None
    valid = (isinstance(info, dict) and isinstance(info.get("size"), int) and 0 < info["size"] <= MAX_SIZE
             and re.fullmatch(r"\d+\.\d+\.\d+", str(info.get("version")))
             and re.fullmatch(r"[0-9a-f]{64}", str(info.get("sha256"))))
    if not valid:
        raise UpdateError("Não foi possível verificar atualizações agora.")
    return info if _number(info["version"]) > _number(VERSION) else None


def download(url: str, info: dict) -> Path:
    file = Path(tempfile.mkdtemp(prefix="painel-")) / "PainelFinanceiro-Setup.exe"
    digest, size = hashlib.sha256(), 0
    try:
        with requests.get(f"{check_url(url)}/app/PainelFinanceiro-Setup.exe", timeout=60, stream=True,
                          allow_redirects=False) as r, open(file, "wb") as out:
            r.raise_for_status()
            for part in r.iter_content(256 * 1024):
                size += len(part)
                if size > info["size"]:
                    break
                digest.update(part)
                out.write(part)
    except (requests.RequestException, OSError) as exc:
        raise UpdateError("O download da atualização falhou. Tente de novo.") from exc
    if size != info["size"] or digest.hexdigest() != info["sha256"]:
        file.unlink()
        raise UpdateError("O arquivo baixado não confere com o publicado. Nada foi instalado.")
    return file


def install(file: Path) -> None:
    """Abre o instalador, que fecha este programa, troca os arquivos e abre a versão nova."""
    try:
        subprocess.Popen([str(file), "/S", "/REABRIR"])
    except OSError as exc:
        raise UpdateError("O Windows bloqueou a atualização porque o instalador não tem assinatura digital. "
                          "A versão atual continua funcionando.") from exc
