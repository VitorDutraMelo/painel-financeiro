"""Convites individuais criados pelo administrador. O código só aparece na criação."""
import secrets
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, func, select

from ..config import get_settings
from ..models import Invite, now
from ..security import Auth, CurrentAuth, Db, digest, fail, rate_limit

router = APIRouter(prefix="/api/invites", tags=["convites"])
DAYS, MAX_OPEN = 7, 20


def require_admin(auth: CurrentAuth) -> Auth:
    if not auth.user.is_admin:
        raise fail(403, "admin_only", "Só quem administra o painel pode criar convites.")
    return auth


Admin = Annotated[Auth, Depends(require_admin)]


class InviteIn(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


def _out(i: Invite) -> dict:
    status = "used" if i.used_at else "open" if i.expires_at > now() else "expired"
    return {"id": str(i.id), "label": i.label, "status": status, "created_at": i.created_at,
            "expires_at": i.expires_at, "used_at": i.used_at}


@router.get("")
def list_invites(auth: Admin, db: Db):
    """Não revela quem usou: só se foi usado e quando."""
    return [_out(i) for i in db.scalars(select(Invite).where(Invite.created_by == auth.user.id)
                                        .order_by(Invite.created_at.desc()).limit(100))]


@router.post("", status_code=201)
def create_invite(data: InviteIn, auth: Admin, db: Db):
    rate_limit(db, "invite", str(auth.user.id), 30, 60)
    waiting = db.scalar(select(func.count()).select_from(Invite).where(
        Invite.created_by == auth.user.id, Invite.used_at.is_(None), Invite.expires_at > now()))
    if waiting >= MAX_OPEN:
        raise fail(409, "too_many_invites", f"Há {MAX_OPEN} convites em aberto. Cancele algum antes "
                   "de criar outro.")
    code = secrets.token_urlsafe(24)
    row = Invite(id=uuid.uuid4(), created_by=auth.user.id, label=data.label, code_hash=digest(code),
                 created_at=now(), expires_at=now() + timedelta(days=DAYS))
    db.add(row)
    db.commit()
    return _out(row) | {"link": f"{get_settings().app_url}/cadastro#convite={code}"}


@router.delete("/{invite_id}", status_code=204)
def delete_invite(invite_id: uuid.UUID, auth: Admin, db: Db):
    """Cancela um convite em aberto ou tira da lista um que já acabou. Não mexe em contas."""
    if not db.scalar(delete(Invite).where(Invite.id == invite_id, Invite.created_by == auth.user.id)
                     .returning(Invite.id)):
        raise fail(404, "not_found", "Convite não encontrado.")
    db.commit()
