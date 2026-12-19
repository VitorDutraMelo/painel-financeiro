"""Gera docs/API.md a partir da própria aplicação.  Uso: python scripts/api_docs.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.main import app  # noqa: E402

spec = app.openapi()
out = ["# API", "", "Gerado por `python scripts/api_docs.py`. Em desenvolvimento, a versão interativa fica em `/api/docs`.", "",
       "- **Sessão**: cookie `HttpOnly`. Toda alteração exige o cabeçalho `X-CSRF-Token`, devolvido em `/api/auth/me`.",
       "- **Conector**: rotas `/api/agent/*` usam `Authorization: Bearer <token do dispositivo>`.",
       "- **Erros**: `{\"detail\": {\"code\", \"message\"}}`. **Valores**: decimais; datas em UTC (ISO 8601).",
       "- **Período**: `period` = today, yesterday, 7d, 30d, month, last_month, year, all ou custom (com `start` e `end`).", "",
       "| Método | Rota | Parâmetros | Corpo |", "|---|---|---|---|"]
for path, methods in spec["paths"].items():
    for method, op in methods.items():
        params = ", ".join(f"`{p['name']}`" for p in op.get("parameters", []) if p["in"] != "header")
        schema = next(iter(op.get("requestBody", {}).get("content", {}).values()), {}).get("schema", {})
        ref = schema.get("$ref", "").rsplit("/", 1)[-1]
        body = ", ".join(f"`{f}`" for f in spec["components"]["schemas"].get(ref, {}).get("properties", {}))
        out.append(f"| {method.upper()} | `{path}` | {params or '—'} | {body or '—'} |")
(ROOT / "docs/API.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
