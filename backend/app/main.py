import logging
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .config import get_settings
from .legal import require_terms
from .routers import account, auth, connection, data, invites, reports
from .security import Db

settings = get_settings()
log = logging.getLogger("painel")
DOCS = "/api/docs" if settings.api_docs and not settings.secure else None
app = FastAPI(title=f"{settings.app_name} — API", version="1.0.0",
              docs_url=DOCS, redoc_url=None,
              openapi_url="/api/openapi.json" if DOCS else None)
for module in (auth, connection, account, invites):
    app.include_router(module.router)
for module in (data, reports):
    app.include_router(module.router, dependencies=[Depends(require_terms)])

MAX_BODY = 2 * 1024 * 1024
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"detail": {"code": code, "message": message}}, status)


def _guard(request: Request) -> JSONResponse | None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    # CSRF: além do token por sessão, recusa envios vindos de outra origem (cobre o login).
    origin = request.headers.get("origin")
    if origin and origin != get_settings().app_url:
        return _error(403, "origin", "Origem não permitida.")
    length = request.headers.get("content-length")
    if length is None and request.headers.get("transfer-encoding"):
        return _error(411, "length_required", "Tamanho da requisição não informado.")
    if length and (not length.isdigit() or int(length) > MAX_BODY):
        return _error(413, "too_large", "Requisição grande demais.")
    return None


@app.middleware("http")
async def security(request: Request, call_next):
    response = _guard(request) or await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    if not (DOCS and request.url.path.startswith(DOCS)):
        h["Content-Security-Policy"] = CSP
    if get_settings().secure:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api"):
        h["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError):
    # Não devolve o valor recebido: pode conter senha.
    loc = exc.errors()[0].get("loc") or ("",)
    field = str(loc[-1])
    short = "precisa ter de 10 a 128 caracteres e não ser repetitiva."
    names = {"email": "E-mail inválido.", "name": "Informe um nome com 2 a 80 caracteres.",
             "adult": "O painel é só para maiores de 18 anos.",
             "terms_version": "Aceite os Termos de Uso e a Política de Privacidade para continuar.",
             "password": f"A senha {short}", "new_password": f"A nova senha {short}"}
    return JSONResponse({"detail": {"code": "validation", "field": field,
                                    "message": names.get(field, f"Valor inválido: {field}.")}}, 422)


@app.exception_handler(Exception)
async def crash(request: Request, exc: Exception):
    log.error("Erro interno em %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return _error(500, "internal", "Erro interno. Tente novamente.")


@app.get("/api/health", tags=["sistema"])
def health(db: Db):
    db.execute(text("select 1"))
    return {"status": "ok"}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
               include_in_schema=False)
def api_missing(path: str):
    return _error(404, "not_found", "Recurso não encontrado.")


_static = Path(settings.static_dir).resolve()
if (_static / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        file = (_static / path).resolve()
        if path and file.is_relative_to(_static) and file.is_file():
            return FileResponse(file)
        return FileResponse(_static / "index.html", headers={"Cache-Control": "no-cache"})
