"""SQLite de um Durable Object como um banco comum do SQLAlchemy.

O armazenamento da Cloudflare é síncrono para consultas, mas proíbe BEGIN/COMMIT em SQL e só
oferece transações por função. Aqui a transação abre na primeira escrita e fecha no commit ou no
rollback, de modo que o resto do código é o mesmo usado com o PostgreSQL.
"""
import logging

from sqlalchemy import create_engine
from sqlalchemy.dialects.sqlite.base import SQLiteDialect
from sqlalchemy.pool import NullPool

from .db import Base, SessionLocal

apilevel, threadsafety, paramstyle = "2.0", 1, "qmark"
MAX_PARAMS = 100
log = logging.getLogger("painel")


class Error(Exception):
    pass


class DatabaseError(Error):
    pass


class OperationalError(DatabaseError):
    pass


class IntegrityError(DatabaseError):
    pass


class InterfaceError(Error):
    pass


class ProgrammingError(DatabaseError):
    pass


class Cursor:
    arraysize = 1
    lastrowid = None
    rowcount = -1

    def __init__(self, conn: "Connection"):
        self._conn, self._rows, self.description = conn, iter(()), None

    def execute(self, sql: str, params=()):
        if len(params) > MAX_PARAMS:
            raise ProgrammingError(f"{len(params)} parâmetros; o limite é {MAX_PARAMS}")
        if sql.lstrip()[:6].upper() not in ("SELECT", "PRAGMA"):
            self._conn.begin()
        # O JavaScript guardaria `true` como texto.
        params = [int(p) if isinstance(p, bool) else p for p in params]
        try:
            names, rows = self._conn.storage.execute(sql, params)
        except Exception as exc:
            kind = IntegrityError if "SQLITE_CONSTRAINT" in str(exc) else OperationalError
            raise kind(str(exc)[:300]) from exc
        self.description = [(n, None, None, None, None, None, None) for n in names] or None
        self._rows = iter([tuple(r) for r in rows])
        return self

    def executemany(self, sql: str, many):
        for params in many:
            self.execute(sql, params)

    def fetchone(self):
        return next(self._rows, None)

    def fetchmany(self, size=1):
        return [r for _, r in zip(range(size), self._rows, strict=False)]

    def fetchall(self):
        return list(self._rows)

    def close(self):
        self._rows = iter(())


class Connection:
    def __init__(self, storage):
        self.storage, self._open = storage, False

    def begin(self):
        if not self._open:
            self.storage.begin()
            self._open = True

    def _end(self, ok: bool):
        if self._open:
            self._open = False
            self.storage.end(ok)

    def commit(self):
        self._end(True)

    def rollback(self):
        self._end(False)

    def close(self):
        self.rollback()

    def cursor(self):
        return Cursor(self)


class Dialect(SQLiteDialect):
    driver = "durable"
    supports_statement_cache = True
    supports_sane_rowcount = supports_sane_multi_rowcount = False

    @classmethod
    def import_dbapi(cls):
        import sys
        return sys.modules[__name__]

    def get_default_isolation_level(self, dbapi_conn):
        return "SERIALIZABLE"


sqlite_version_info = (3, 46, 0)


def bind(storage):
    """Liga a aplicação ao armazenamento e cria ou atualiza as tabelas."""
    from sqlalchemy.dialects import registry
    registry.register("sqlite.durable", __name__, "Dialect")
    engine = create_engine("sqlite+durable://", creator=lambda: Connection(storage), poolclass=NullPool)
    SessionLocal.configure(bind=engine)
    migrate(engine)
    return engine


# Mudanças de estrutura depois da primeira publicação: acrescente comandos ao fim, nunca altere os
# anteriores. Um banco novo nasce dos modelos e já recebe a última versão.
MIGRATIONS: list[list[str]] = [
    ["ALTER TABLE users ADD COLUMN invited_at BIGINT",
     "CREATE TABLE used_invites (code_hash VARCHAR(64) NOT NULL PRIMARY KEY, used_at BIGINT NOT NULL)"],
    ["ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT 0 NOT NULL",
     # Quem já era o único usuário é quem instalou o painel. Havendo mais de um, ninguém é promovido.
     "UPDATE users SET is_admin = 1 WHERE (SELECT count(*) FROM users) = 1",
     "CREATE TABLE acceptances (user_id CHAR(32) NOT NULL REFERENCES users (id) ON DELETE CASCADE, "
     "kind VARCHAR(10) NOT NULL, version VARCHAR(20) NOT NULL, accepted_at BIGINT NOT NULL, "
     "PRIMARY KEY (user_id, kind, version))",
     "CREATE TABLE invites (id CHAR(32) NOT NULL PRIMARY KEY, created_by CHAR(32) NOT NULL "
     "REFERENCES users (id) ON DELETE CASCADE, label VARCHAR(60) NOT NULL, code_hash VARCHAR(64) "
     "NOT NULL UNIQUE, created_at BIGINT NOT NULL, expires_at BIGINT NOT NULL, used_at BIGINT)",
     "CREATE INDEX ix_invites_created_by ON invites (created_by)"],
]


def _totals(c) -> str:
    """Só quantidades, para conferir no log que uma atualização preservou os dados."""
    return " ".join(f"{t}={c.exec_driver_sql(f'SELECT count(*) FROM {t}').scalar()}"  # noqa: S608
                    for t in ("users", "devices", "trades", "cash_movements", "balance_snapshots"))


def migrate(engine) -> None:
    latest = len(MIGRATIONS) + 1
    with engine.begin() as c:
        c.exec_driver_sql("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
        current = c.exec_driver_sql("SELECT max(version) FROM schema_version").scalar()
        if current == latest:
            return
        if current is None:
            Base.metadata.create_all(c, checkfirst=False)  # a checagem usa PRAGMA proibido aqui
        else:
            before = _totals(c)
            for commands in MIGRATIONS[current - 1:]:
                for sql in commands:
                    c.exec_driver_sql(sql)
            log.warning("Banco atualizado de %s para %s. Antes: %s. Depois: %s.",
                        current, latest, before, _totals(c))
        c.exec_driver_sql("DELETE FROM schema_version")
        c.exec_driver_sql("INSERT INTO schema_version VALUES (?)", (latest,))
