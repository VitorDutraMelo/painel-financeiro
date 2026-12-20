"""Atualização de um banco da Cloudflare que já está em uso."""
from pathlib import Path

import sqlalchemy as sa

from app.db import Base
from app.durable import MIGRATIONS, Connection, migrate

from .fake_storage import FakeStorage


def _shape(storage):
    """Colunas e índices de cada tabela, incluindo chaves e restrições de unicidade."""
    rows = lambda sql: storage.execute(sql, [])[1]  # noqa: E731
    out = {}
    for (table,) in rows("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        columns = sorted(tuple(c[1:]) for c in rows(f"PRAGMA table_info({table})"))
        indexes = sorted((i[2], i[3], i[4], tuple(c[2] for c in rows(f"PRAGMA index_info({i[1]})")))
                         for i in rows(f"PRAGMA index_list({table})"))
        out[table] = columns, indexes
    return out


def _engine(storage):
    from sqlalchemy.dialects import registry
    registry.register("sqlite.durable", "app.durable", "Dialect")
    return sa.create_engine("sqlite+durable://", creator=lambda: Connection(storage),
                            poolclass=sa.pool.NullPool)


def test_published_database_is_upgraded_in_place():
    fresh = FakeStorage()
    migrate(_engine(fresh))
    latest = _shape(fresh)
    assert {t.name for t in Base.metadata.sorted_tables} < set(latest)

    storage = FakeStorage()
    run = lambda sql: storage.execute(sql, [])[1]  # noqa: E731
    for sql in (Path(__file__).parent / "schema_v3.sql").read_text(encoding="utf-8").split(";\n"):
        if sql.strip():
            run(sql)
    run("CREATE TABLE schema_version (version INTEGER NOT NULL)")
    run("INSERT INTO schema_version VALUES (3)")
    run("INSERT INTO users (id, name, email, password_hash, timezone, notification_prefs, is_admin, "
        "created_at) VALUES ('a', 'Ana', 'a@x.com', 'h', 'UTC', '{}', 1, 1)")
    run("INSERT INTO connections (user_id, status, balance_id, currency, available, open_positions_known, "
        "rejected_count, synced_until, data_version) VALUES ('a', 'connected', '777', 'BRL', 5, 1, 2, 9, 4)")
    run("INSERT INTO risk_settings (user_id, daily_loss_limit) VALUES ('a', 7)")
    run("INSERT INTO cash_movements VALUES ('m', 'a', 'deposit', 3, 'BRL', 1, '')")
    run("INSERT INTO balance_snapshots VALUES ('s', 'a', 1, 5, 5)")
    for i in range(3):
        run("INSERT INTO trades (id, user_id, balance_id, external_id, instrument_type, asset, currency, "
            f"invested, net_pnl, opened_at, closed_at, status, imported_at) VALUES ('t{i}', 'a', '777', "
            f"'{i}', 'turbo-option', 'X', 'BRL', 10, {i}, 1, 2, 'closed', 3)")
    migrate(_engine(storage))
    migrate(_engine(storage))  # repetir não faz nada

    assert _shape(storage) == latest
    assert run("SELECT broker, balance_id, currency, available, rejected_count, synced_until, data_version, "
               "status FROM connections ORDER BY broker DESC") == [
        ("iqoption", "777", "BRL", 5, 2, 9, 4, "connected"),
        ("bullex", None, None, None, 0, None, 0, "disconnected")]
    assert run("SELECT broker, external_id, net_pnl FROM trades ORDER BY id") == [
        ("iqoption", str(i), i) for i in range(3)]
    assert run("SELECT broker FROM cash_movements UNION ALL SELECT broker FROM balance_snapshots") == [
        ("iqoption",)] * 2
    assert run("SELECT daily_loss_limit, currency FROM risk_settings") == [(7, "BRL")]
    assert run("SELECT version FROM schema_version") == [(len(MIGRATIONS) + 1,)]
