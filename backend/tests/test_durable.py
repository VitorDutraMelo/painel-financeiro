"""Atualização de um banco da Cloudflare que já está em uso."""
import sqlalchemy as sa

from app.db import Base
from app.durable import MIGRATIONS, Connection, migrate

from .fake_storage import FakeStorage


def _shape(storage):
    tables = [r[0] for r in storage.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", [])[1]]
    return {t: {c[1] for c in storage.execute(f"PRAGMA table_info({t})", [])[1]} for t in tables}


def _engine(storage):
    from sqlalchemy.dialects import registry
    registry.register("sqlite.durable", "app.durable", "Dialect")
    return sa.create_engine("sqlite+durable://", creator=lambda: Connection(storage),
                            poolclass=sa.pool.NullPool)


def test_published_database_is_upgraded_in_place():
    storage = FakeStorage()
    engine = _engine(storage)
    migrate(engine)
    latest = _shape(storage)
    assert {t.name for t in Base.metadata.sorted_tables} < set(latest)
    # Volta ao formato da primeira publicação, com um usuário dentro.
    storage.execute("ALTER TABLE users DROP COLUMN invited_at", [])
    storage.execute("DROP TABLE used_invites", [])
    storage.execute("ALTER TABLE users DROP COLUMN is_admin", [])
    storage.execute("DROP TABLE acceptances", [])
    storage.execute("DROP TABLE invites", [])
    storage.execute("UPDATE schema_version SET version = 1", [])
    storage.execute("INSERT INTO users (id, name, email, password_hash, timezone, notification_prefs, "
                    "created_at) VALUES ('a', 'Ana', 'a@x.com', 'h', 'UTC', '{}', 1)", [])
    migrate(engine)
    migrate(engine)  # repetir não faz nada
    assert _shape(storage) == latest
    assert storage.execute("SELECT email FROM users", [])[1] == [("a@x.com",)]
    assert storage.execute("SELECT is_admin FROM users", [])[1] == [(1,)]  # único usuário: administra
    assert storage.execute("SELECT version FROM schema_version", [])[1] == [(len(MIGRATIONS) + 1,)]
