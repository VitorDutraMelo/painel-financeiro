"""Tipos exatos nos dois bancos.

O SQLite não tem decimal nem data com fuso. Lá, dinheiro é um inteiro em milionésimos e data é um
inteiro em microssegundos (UTC): somas, comparações e ordenação continuam exatas. Dinheiro entra e
sai como texto porque o JavaScript dos Workers só é exato até 2^53.
"""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, Numeric, String, cast
from sqlalchemy.types import TypeDecorator

MICRO = 1_000_000
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_STORED = Numeric(20, 6).with_variant(BigInteger(), "sqlite")


class _Read(TypeDecorator):
    """Valor lido: texto no SQLite, decimal no PostgreSQL."""
    impl = Numeric(20, 6)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(String() if dialect.name == "sqlite" else Numeric(20, 6))

    def process_result_value(self, value, dialect):
        if value is None or dialect.name != "sqlite":
            return value
        return (Decimal(value) / MICRO).quantize(Decimal("0.000001"))


class Money(TypeDecorator):
    impl = Numeric(20, 6)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(BigInteger() if dialect.name == "sqlite" else Numeric(20, 6))

    def process_bind_param(self, value, dialect):
        if value is None or dialect.name != "sqlite":
            return value
        return str(int((Decimal(value) * MICRO).to_integral_value()))

    def bind_expression(self, bindvalue):
        return cast(bindvalue, _STORED)

    def column_expression(self, column):
        return cast(column, _Read())


class Moment(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(
            BigInteger() if dialect.name == "sqlite" else DateTime(timezone=True))

    def process_bind_param(self, value, dialect):
        if value is None or dialect.name != "sqlite":
            return value
        return (value - EPOCH) // timedelta(microseconds=1)

    def process_result_value(self, value, dialect):
        if value is None or dialect.name != "sqlite":
            return value
        return EPOCH + timedelta(microseconds=int(value))
