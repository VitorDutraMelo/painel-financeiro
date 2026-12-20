"""Acesso ao banco. PostgreSQL no computador; SQLite de um Durable Object na Cloudflare."""
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _engine() -> Engine | None:
    s = get_settings()
    if s.database_url.startswith("durable:"):
        return None  # o armazenamento só existe quando o objeto inicia: ver durable.py
    if s.database_url.startswith("sqlite"):
        engine = create_engine(s.database_url)
        event.listen(engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
        return engine
    return create_engine(
        s.sqlalchemy_url, pool_pre_ping=True, pool_size=s.db_pool_size, max_overflow=s.db_pool_size,
        # Sem prepared statements: compatível com poolers (Neon/PgBouncer).
        connect_args={"prepare_threshold": None})


engine = _engine()
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def insert(db: Session, table):
    """INSERT com ON CONFLICT, que tem a mesma forma nos dois bancos."""
    module = sqlite if db.get_bind().dialect.name == "sqlite" else postgresql
    return module.insert(table)


def max_params(db: Session) -> int:
    """Parâmetros por comando: o Durable Object aceita 100."""
    return 100 if db.get_bind().dialect.name == "sqlite" else 10_000
