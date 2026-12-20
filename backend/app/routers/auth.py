import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Request, Response
from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from .. import legal
from ..config import get_settings
from ..db import insert
from ..emailer import EmailError, Mail, available, send, send_quietly
from ..models import Connection, EmailToken, Invite, RiskSettings, UsedInvite, User, UserSession, now
from ..security import (
    CurrentAuth,
    Db,
    clear_limit,
    client_ip,
    create_session,
    digest,
    fail,
    hash_password,
    new_token,
    rate_limit,
    revoke_sessions,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["autenticação"])


def _strong(value: str) -> str:
    if len(set(value)) < 5:
        raise ValueError("Use uma senha menos repetitiva")
    return value


Password = Annotated[str, Field(min_length=10, max_length=128), AfterValidator(_strong)]
AnyPassword = Annotated[str, Field(min_length=1, max_length=128)]
Email = Annotated[EmailStr, AfterValidator(str.lower)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]


class RegisterIn(BaseModel):
    name: Name
    email: Email
    password: Password
    invite: str | None = Field(default=None, max_length=100)
    terms_version: str = Field(max_length=20)  # versão dos Termos e da Política que a pessoa leu
    adult: Literal[True]


class AcceptIn(BaseModel):
    kind: legal.Kind
    version: str = Field(max_length=20)
    adult: Literal[True]


class LoginIn(BaseModel):
    email: Email
    password: AnyPassword


class EmailIn(BaseModel):
    email: Email


class TokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class ResetIn(TokenIn):
    password: Password


class ChangePasswordIn(BaseModel):
    current_password: AnyPassword
    new_password: Password


def user_out(db, user: User, csrf: str) -> dict:
    return {"id": str(user.id), "name": user.name, "email": user.email, "timezone": user.timezone,
            "display_currency": user.display_currency, "is_admin": user.is_admin,
            "documents": legal.accepted(db, user),
            "notification_prefs": user.notification_prefs, "csrf_token": csrf}


def _issue(db, user: User, kind: str, hours: int) -> str:
    db.execute(update(EmailToken).where(
        EmailToken.user_id == user.id, EmailToken.kind == kind, EmailToken.used_at.is_(None)
    ).values(used_at=now()))
    token = new_token()
    db.add(EmailToken(user_id=user.id, kind=kind, token_hash=digest(token),
                      expires_at=now() + timedelta(hours=hours)))
    db.commit()
    return token


def _consume(db, token: str, kind: str) -> User:
    user_id = db.scalar(update(EmailToken).where(
        EmailToken.token_hash == digest(token), EmailToken.kind == kind,
        EmailToken.used_at.is_(None), EmailToken.expires_at > now()
    ).values(used_at=now()).returning(EmailToken.user_id))
    if not user_id:
        raise fail(400, "invalid_token", "Este link é inválido ou expirou. Solicite um novo.")
    return db.get_one(User, user_id)


def _guard_mail(db, email: str) -> None:
    """Roda antes de consultar a conta: a resposta é igual exista ela ou não."""
    s = get_settings()
    if s.env != "test" and not s.email_configured:
        raise fail(503, "email_unavailable", "Por enquanto, só é possível criar conta com convite. "
                   "A recuperação de senha por e-mail também não está ativa.")
    if not available():
        raise fail(503, "email_unavailable",
                   "O envio de e-mails está indisponível agora. Tente de novo em alguns minutos.",
                   headers={"Retry-After": "60"})
    rate_limit(db, "mail-to", email, 8, 24 * 60)


def _verification(db, user: User) -> tuple[str, Mail]:
    s, to = get_settings(), user.email
    # O token vai no fragmento (#) para não aparecer em logs de servidor. O nome digitado no
    # cadastro não entra na mensagem: serviria para mandar texto alheio a terceiros.
    link = f"{s.app_url}/confirmar-email#token={_issue(db, user, 'verify', 24)}"
    return to, Mail(f"Confirme seu e-mail — {s.app_name}", "Confirme seu e-mail para ativar sua conta.",
                    "Confirmar e-mail", link,
                    "O link vale por 24 horas. Se não foi você, ignore esta mensagem.")


NEUTRAL = {"message": "Se os dados estiverem corretos, você receberá um e-mail em instantes."}


def _create_user(db, data: "RegisterIn", password_hash: str, invited: bool = False,
                 first: bool = False) -> User:
    user = User(id=uuid.uuid4(), name=data.name, email=data.email, password_hash=password_hash,
                invited_at=now() if invited else None, is_admin=first)
    db.add(user)
    db.flush()
    db.add_all([Connection(user_id=user.id), RiskSettings(user_id=user.id)])
    legal.record(db, user, "terms", data.terms_version)
    db.commit()
    return user


def _open_invite(code: str):
    return Invite.code_hash == digest(code), Invite.used_at.is_(None), Invite.expires_at > now()


def _invite_listed(code: str | None) -> bool:
    """Convites de `npm run invite`, guardados no segredo INVITES."""
    valid = [i.strip().partition(":") for i in get_settings().invites.split(",")]
    return bool(code) and any(
        h == digest(code) and until.isdigit() and int(until) > now().timestamp() for h, _, until in valid)


def _use_invite(db, code: str) -> None:
    """Gasta o convite na mesma transação que cria a conta."""
    if db.scalar(update(Invite).where(*_open_invite(code)).values(used_at=now()).returning(Invite.id)):
        return
    key = digest(code)
    if not _invite_listed(code) or not db.scalar(insert(db, UsedInvite).values(code_hash=key, used_at=now())
                                   .on_conflict_do_nothing().returning(UsedInvite.code_hash)):
        db.rollback()
        raise fail(400, "invalid_invite", "Este convite é inválido, expirou ou já foi usado.")


def _register_direct(db, data: "RegisterIn") -> dict:
    """Com convite ou no ambiente local. O e-mail continua marcado como não confirmado."""
    password_hash = hash_password(data.password)
    if data.invite:
        _use_invite(db, data.invite)
    taken = fail(409, "email_taken", "Este e-mail já tem uma conta. Entre com a sua senha.")
    if db.scalar(select(User.id).where(User.email == data.email)):
        db.rollback()  # o convite continua valendo
        raise taken
    try:
        # A primeira conta de uma instalação nova administra os convites.
        first = db.scalar(select(User.id).limit(1)) is None
        _create_user(db, data, password_hash, invited=bool(data.invite), first=first)
    except IntegrityError:
        db.rollback()
        raise taken from None
    return {"message": "Conta criada.", "verification_required": False}


@router.post("/register", status_code=202)
def register(data: RegisterIn, request: Request, db: Db):
    legal.check("terms", data.terms_version)
    invited = data.invite and (_invite_listed(data.invite) or db.scalar(
        select(Invite.id).where(*_open_invite(data.invite))))
    if not invited:  # quem tem convite não é barrado pelo limite da rede
        rate_limit(db, "register", client_ip(request), 10, 60)
    if data.email.split("@")[0] in data.password.lower():
        raise fail(422, "weak_password", "A senha não pode conter o seu e-mail.")
    if data.invite or not get_settings().require_email_verification:
        return _register_direct(db, data)
    _guard_mail(db, data.email)
    password_hash = hash_password(data.password)  # sempre calcula: mesmo tempo nos dois casos
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None:
        try:
            user = _create_user(db, data, password_hash)
        except IntegrityError:  # cadastro simultâneo do mesmo e-mail
            db.rollback()
            return NEUTRAL
        to, mail = _verification(db, user)
    elif user.email_verified_at or user.invited_at:  # ninguém assume uma conta já em uso
        s = get_settings()
        to, mail = user.email, Mail(
            f"Você já tem uma conta — {s.app_name}",
            "Alguém tentou criar uma conta com este e-mail, que já está cadastrado.",
            "Entrar", f"{s.app_url}/entrar",
            "Se esqueceu a senha, use a opção de recuperação na tela de entrada.")
        db.rollback()
    else:
        # Conta nunca confirmada: vale o cadastro mais recente, para que ninguém consiga
        # "reservar" o e-mail de outra pessoa com uma senha própria.
        user.name, user.password_hash = data.name, password_hash
        to, mail = _verification(db, user)
    # Os três caminhos enviam, então informar a falha não revela se a conta existe.
    try:
        send(to, mail)
    except EmailError as exc:
        raise fail(502, "email_failed", "Não conseguimos enviar o e-mail de confirmação. "
                   "Confira o endereço e tente de novo em um minuto.") from exc
    return NEUTRAL


@router.post("/resend-verification", status_code=202)
def resend(data: EmailIn, request: Request, db: Db, tasks: BackgroundTasks):
    rate_limit(db, "resend-ip", client_ip(request), 20, 60)
    rate_limit(db, "resend", data.email, 3, 60)
    _guard_mail(db, data.email)
    user = db.scalar(select(User).where(User.email == data.email))
    if user and not user.email_verified_at:
        tasks.add_task(send_quietly, *_verification(db, user))
    return NEUTRAL


@router.post("/verify-email")
def verify_email(data: TokenIn, request: Request, db: Db):
    rate_limit(db, "verify", client_ip(request), 30, 60)
    user = _consume(db, data.token, "verify")
    user.email_verified_at = user.email_verified_at or now()
    db.commit()
    return {"message": "E-mail confirmado. Você já pode entrar."}


@router.post("/login")
def login(data: LoginIn, request: Request, response: Response, db: Db):
    ip = client_ip(request)
    rate_limit(db, "login-ip", ip, 50, 15)
    rate_limit(db, "login", f"{data.email}|{ip}", 6, 15)
    rate_limit(db, "login-email", data.email, 40, 60)
    user = db.scalar(select(User).where(User.email == data.email))
    if not verify_password(data.password, user.password_hash if user else None):
        raise fail(401, "invalid_credentials", "E-mail ou senha incorretos.")
    if get_settings().require_email_verification and not (user.email_verified_at or user.invited_at):
        raise fail(403, "email_not_verified", "Confirme seu e-mail antes de entrar.")
    clear_limit(db, "login", f"{data.email}|{ip}")
    clear_limit(db, "login-email", data.email)
    token, session = create_session(db, user, request)
    db.commit()
    set_cookie(response, token)
    return user_out(db, user, session.csrf_token)


def set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(s.cookie_name, token, max_age=s.session_days * 86400, httponly=True,
                        secure=s.secure, samesite="lax", path="/")


def drop_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.cookie_name, path="/", secure=s.secure, httponly=True, samesite="lax")


@router.post("/logout", status_code=204)
def logout(auth: CurrentAuth, response: Response, db: Db):
    db.delete(auth.session)
    db.commit()
    drop_cookie(response)


@router.get("/me")
def me(auth: CurrentAuth, request: Request, response: Response, db: Db):
    """Também renova a sessão de quem usa o painel, até o limite de `session_max_days`."""
    s, row = get_settings(), auth.session
    until = min(now() + timedelta(days=s.session_days), row.created_at + timedelta(days=s.session_max_days))
    if until - row.expires_at > timedelta(days=1):
        row.expires_at = until
        db.commit()
        set_cookie(response, request.cookies[s.cookie_name])
    return user_out(db, auth.user, row.csrf_token)


@router.post("/accept")
def accept(data: AcceptIn, auth: CurrentAuth, db: Db):
    """Registra a versão aceita dos Termos ou do aviso de risco da corretora."""
    legal.record(db, auth.user, data.kind, data.version)
    db.commit()
    return user_out(db, auth.user, auth.session.csrf_token)


@router.post("/forgot-password", status_code=202)
def forgot(data: EmailIn, request: Request, db: Db, tasks: BackgroundTasks):
    rate_limit(db, "forgot-ip", client_ip(request), 20, 60)
    rate_limit(db, "forgot", data.email, 3, 60)
    _guard_mail(db, data.email)
    user = db.scalar(select(User).where(User.email == data.email))
    if user:
        s, to = get_settings(), user.email
        link = f"{s.app_url}/redefinir-senha#token={_issue(db, user, 'reset', 1)}"
        tasks.add_task(send_quietly, to, Mail(
            f"Redefinição de senha — {s.app_name}", "Recebemos um pedido para criar uma nova senha.",
            "Criar nova senha", link,
            "O link vale por 1 hora e só funciona uma vez. Se não foi você, ignore esta mensagem."))
    return NEUTRAL


@router.post("/reset-password")
def reset(data: ResetIn, request: Request, db: Db):
    rate_limit(db, "reset", client_ip(request), 20, 60)
    user = _consume(db, data.token, "reset")
    user.password_hash = hash_password(data.password)
    user.email_verified_at = user.email_verified_at or now()  # provou acesso ao e-mail
    revoke_sessions(db, user.id)
    db.commit()
    return {"message": "Senha redefinida. Entre com a nova senha."}


@router.post("/change-password")
def change_password(data: ChangePasswordIn, auth: CurrentAuth, db: Db):
    rate_limit(db, "reauth", str(auth.user.id), 10, 15)
    if not verify_password(data.current_password, auth.user.password_hash):
        raise fail(400, "invalid_credentials", "A senha atual está incorreta.")
    auth.user.password_hash = hash_password(data.new_password)
    revoke_sessions(db, auth.user.id, keep=auth.session.id)
    db.commit()
    return {"message": "Senha alterada. As outras sessões foram encerradas."}


@router.get("/sessions")
def sessions(auth: CurrentAuth, db: Db):
    rows = db.scalars(select(UserSession).where(
        UserSession.user_id == auth.user.id, UserSession.expires_at > now()
    ).order_by(UserSession.last_seen_at.desc()))
    return [{"id": str(r.id), "user_agent": r.user_agent, "created_at": r.created_at,
             "last_seen_at": r.last_seen_at, "current": r.id == auth.session.id} for r in rows]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: uuid.UUID, auth: CurrentAuth, db: Db):
    row = db.scalar(select(UserSession).where(
        UserSession.id == session_id, UserSession.user_id == auth.user.id))
    if not row:
        raise fail(404, "not_found", "Sessão não encontrada.")
    db.delete(row)
    db.commit()


@router.post("/logout-others", status_code=204)
def logout_others(auth: CurrentAuth, db: Db):
    revoke_sessions(db, auth.user.id, keep=auth.session.id)
    db.commit()
