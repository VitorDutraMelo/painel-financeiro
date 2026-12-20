"""Armazenamento de Durable Object simulado, com as mesmas restrições do real."""
import sqlite3
import threading


class FakeStorage:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.lock = threading.RLock()

    def execute(self, sql: str, params: list):
        assert not sql.lstrip().upper().startswith(("BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT"))
        assert "PRAGMA temp." not in sql
        assert len(sql) < 100_000 and len(params) <= 100
        for p in params:
            assert p is None or type(p) in (str, int, float), f"tipo não aceito: {type(p)}"
            assert type(p) is not int or abs(p) < 2**53, "inteiro perderia precisão"
        with self.lock:
            try:
                cur = self.db.execute(sql, params)
            except sqlite3.IntegrityError as exc:
                raise RuntimeError(f"Error: {exc}: SQLITE_CONSTRAINT") from exc
            rows = cur.fetchall()
            for value in (v for r in rows for v in r):
                assert type(value) is not int or abs(value) < 2**53, "inteiro perderia precisão"
            return [d[0] for d in cur.description or ()], rows

    def begin(self):
        self.lock.acquire()
        self.db.execute("BEGIN")

    def end(self, ok: bool):
        try:
            self.db.execute("COMMIT" if ok else "ROLLBACK")
        finally:
            self.lock.release()
