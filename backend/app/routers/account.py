from typing import Annotated
from zoneinfo import available_timezones

from fastapi import APIRouter, Response
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import select

from .. import fx
from ..config import get_settings
from ..models import Acceptance, Connection, Notification, Trade, now
from ..security import CurrentAuth, Db, fail, rate_limit, verify_password
from ..services import NOTIFICATION_KINDS, risk_status
from .auth import AnyPassword, Name, drop_cookie, user_out
from .data import list_movements, trade_out

router = APIRouter(prefix="/api/account", tags=["conta"])


def _tz(v: str) -> str:
    if v not in available_timezones():
        raise ValueError("fuso horário desconhecido")
    return v


def _currency(v: str | None) -> str | None:
    if v is not None and v not in fx.CURRENCIES:
        raise ValueError("moeda não suportada")
    return v


class ProfileIn(BaseModel):
    name: Name
    timezone: Annotated[str, AfterValidator(_tz)]
    display_currency: Annotated[str | None, AfterValidator(_currency)] = None
    notification_prefs: dict[str, bool] = Field(max_length=20)


@router.put("")
def update_profile(data: ProfileIn, auth: CurrentAuth, db: Db):
    if set(data.notification_prefs) - set(NOTIFICATION_KINDS):
        raise fail(422, "invalid_prefs", "Preferência de notificação desconhecida.")
    for k, v in data.model_dump().items():
        setattr(auth.user, k, v)
    db.commit()
    return user_out(db, auth.user, auth.session.csrf_token)


@router.get("/options")
def options(auth: CurrentAuth):
    zones = sorted(t for t in available_timezones() if "/" in t and not t.startswith("Etc"))
    return {"currencies": fx.CURRENCIES, "notification_kinds": NOTIFICATION_KINDS,
            "timezones": [*zones, "UTC"]}


@router.get("/fx")
def display_rate(auth: CurrentAuth, db: Db):
    """Taxa usada só para exibição. `failed` avisa quando a fonte não respondeu."""
    base, target = db.get_one(Connection, auth.user.id).currency, auth.user.display_currency
    if not base or not target or base == target:
        return {"rate": None, "failed": False}
    value = fx.rate(base, target)
    return {"rate": value, "failed": value is None}


@router.get("/export")
def export(auth: CurrentAuth, db: Db, response: Response):
    u = auth.user
    conn = db.get_one(Connection, u.id)
    response.headers["Content-Disposition"] = 'attachment; filename="meus-dados.json"'
    trades = db.scalars(select(Trade).where(Trade.user_id == u.id).order_by(Trade.opened_at))
    notes = db.scalars(select(Notification).where(Notification.user_id == u.id)
                       .order_by(Notification.created_at))
    return {
        "exportado_em": now(), "aplicacao": get_settings().app_name,
        "usuario": {"nome": u.name, "email": u.email, "criado_em": u.created_at,
                    "fuso": u.timezone, "moeda_exibicao": u.display_currency,
                    "notificacoes": u.notification_prefs},
        "aceites": [{"documento": a.kind, "versao": a.version, "data": a.accepted_at} for a in
                    db.scalars(select(Acceptance).where(Acceptance.user_id == u.id)
                               .order_by(Acceptance.accepted_at))],
        "conexao": {"status": conn.status, "conta": conn.balance_id, "moeda": conn.currency,
                    "ultima_sincronizacao": conn.last_sync_at},
        "risco": risk_status(db, u), "movimentacoes": list_movements(auth, db),
        "operacoes": [trade_out(t) for t in trades],
        "avisos": [{"titulo": n.title, "texto": n.body, "data": n.created_at} for n in notes],
    }


class DeleteIn(BaseModel):
    password: AnyPassword


@router.post("/delete", status_code=204)
def delete_account(data: DeleteIn, auth: CurrentAuth, db: Db, response: Response):
    rate_limit(db, "reauth", str(auth.user.id), 10, 15)
    if not verify_password(data.password, auth.user.password_hash):
        raise fail(400, "invalid_credentials", "Senha incorreta.")
    db.delete(auth.user)  # ON DELETE CASCADE remove todos os dados
    db.commit()
    drop_cookie(response)
