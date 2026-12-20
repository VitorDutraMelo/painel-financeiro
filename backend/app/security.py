import hashlib
import secrets
import uuid
from datetime import timedelta
from functools import lru_cache
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import case, delete, func, literal, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db, insert
from .models import TS, Device, RateLimit, User, UserSession, now

Db = Annotated[Session, Depends(get_db)]


@lru_cache
def _hasher() -> PasswordHasher:  # Argon2id
    s = get_settings()
    return PasswordHasher(time_cost=s.argon2_time, memory_cost=s.argon2_memory_kib,
                          parallelism=s.argon2_lanes)


@lru_cache
def _dummy_hash() -> str:
    return _hasher().hash(secrets.token_hex(16))


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    """Gasta o mesmo tempo quando o usuário não existe, para não revelar e-mails."""
    try:
        _hasher().verify(hashed or _dummy_hash(), password)
        return hashed is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def fail(status: int, code: str, message: str, **kw) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message}, **kw)


def client_ip(request: Request) -> str:
    hops = get_settings().trusted_proxy_hops
    if hops:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= hops:
            return chain[-hops]
    return request.client.host if request.client else "?"


def rate_limit(db: Session, scope: str, subject: str, limit: int, minutes: int) -> None:
    """Contador atômico no banco: vale para várias instâncias da aplicação."""
    key, t = digest(f"{scope}:{subject}"), now()
    expired = RateLimit.reset_at <= t
    fresh = literal(t + timedelta(minutes=minutes), TS)
    count = db.scalar(
        insert(db, RateLimit).values(key=key, reset_at=fresh, count=1)
        .on_conflict_do_update(index_elements=[RateLimit.key], set_={
            "count": case((expired, 1), else_=RateLimit.count + 1),
            "reset_at": case((expired, fresh), else_=RateLimit.reset_at)})
        .returning(RateLimit.count))
    if secrets.randbelow(200) == 0:
        db.execute(delete(RateLimit).where(RateLimit.reset_at < t))
    db.commit()
    if count > limit:
        raise fail(429, "rate_limited", "Muitas tentativas. Aguarde alguns minutos e tente de novo.",
                   headers={"Retry-After": str(minutes * 60)})


def clear_limit(db: Session, scope: str, subject: str) -> None:
    db.execute(delete(RateLimit).where(RateLimit.key == digest(f"{scope}:{subject}")))


def create_session(db: Session, user: User, request: Request) -> tuple[str, UserSession]:
    token = new_token()
    row = UserSession(
        user_id=user.id, token_hash=digest(token), csrf_token=new_token(),
        user_agent=request.headers.get("user-agent", "")[:200],
        expires_at=now() + timedelta(days=get_settings().session_days))
    db.execute(delete(UserSession).where(UserSession.expires_at < now()))
    db.add(row)
    return token, row


def revoke_sessions(db: Session, user_id: uuid.UUID, keep: uuid.UUID | None = None) -> None:
    q = delete(UserSession).where(UserSession.user_id == user_id)
    if keep:
        q = q.where(UserSession.id != keep)
    db.execute(q)


class Auth:
    def __init__(self, user: User, session: UserSession):
        self.user, self.session = user, session


def require_user(request: Request, db: Db) -> Auth:
    token = request.cookies.get(get_settings().cookie_name)
    row = token and db.execute(
        select(UserSession, User).join(User, User.id == UserSession.user_id)
        .where(UserSession.token_hash == digest(token), UserSession.expires_at > now())).first()
    if not row:
        raise fail(401, "unauthenticated", "Faça login para continuar.")
    session, user = row
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        sent = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(sent.encode(), session.csrf_token.encode()):
            raise fail(403, "csrf", "Sessão desatualizada. Recarregue a página.")
    if now() - session.last_seen_at > timedelta(minutes=5):
        session.last_seen_at = now()
        db.commit()
    return Auth(user, session)


CurrentAuth = Annotated[Auth, Depends(require_user)]


def require_device(db: Db, authorization: Annotated[str, Header()] = "") -> Device:
    scheme, _, token = authorization.partition(" ")
    device = scheme.lower() == "bearer" and token and db.scalar(
        select(Device).where(Device.token_hash == digest(token)))
    if not device:
        raise fail(401, "device_revoked", "Conector não autorizado. Gere um novo código de pareamento.")
    return device


CurrentDevice = Annotated[Device, Depends(require_device)]


def count_of(db: Session, query) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0
