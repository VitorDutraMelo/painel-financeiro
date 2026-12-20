"""Versões vigentes dos documentos e registro de aceite.

O texto fica em frontend/src/legal/. Ao mudar o sentido de um documento, troque a versão aqui e na
primeira linha do arquivo: todos precisam aceitar de novo antes de continuar.
"""
from typing import Literal

from sqlalchemy import select

from .db import insert
from .models import Acceptance, User, now
from .security import CurrentAuth, Db, fail

Kind = Literal["terms", "risk"]
VERSIONS: dict[str, str] = {"terms": "2026-12-20.3", "risk": "2026-12-20.2"}


def accepted(db, user: User) -> dict[str, dict]:
    """Aceites da versão vigente; `accepted_at` vazio quando falta aceitar."""
    rows = {(a.kind, a.version): a.accepted_at for a in
            db.scalars(select(Acceptance).where(Acceptance.user_id == user.id))}
    return {k: {"version": v, "accepted_at": rows.get((k, v))} for k, v in VERSIONS.items()}


def record(db, user: User, kind: str, version: str) -> None:
    """Grava o aceite da versão que a pessoa viu. Não confirma a transação."""
    check(kind, version)
    db.execute(insert(db, Acceptance).values(user_id=user.id, kind=kind, version=version,
                                             accepted_at=now()).on_conflict_do_nothing())


def check(kind: str, version: str | None) -> None:
    if version != VERSIONS[kind]:
        raise fail(409, "terms_outdated", "Este documento foi atualizado. Recarregue a página e leia "
                   "a versão atual antes de aceitar.")


def require(db, user: User, kind: str, message: str) -> None:
    if db.get(Acceptance, (user.id, kind, VERSIONS[kind])) is None:
        raise fail(403, f"{kind}_required", message)


def require_terms(auth: CurrentAuth, db: Db) -> None:
    """Para as rotas que mostram ou recebem dados do painel. Sair, exportar, desvincular e excluir
    a conta continuam livres para quem não aceitar."""
    require(db, auth.user, "terms", "Aceite os Termos de Uso para continuar.")
