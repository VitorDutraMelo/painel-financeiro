"""Painel Financeiro para Windows: o painel web e o conector num só aplicativo."""
from pathlib import Path

VERSION = (Path(__file__).parent / "versao.txt").read_text(encoding="ascii").strip()
PANEL_URL = "https://painel-financeiro.vitordutra1125.workers.dev"
