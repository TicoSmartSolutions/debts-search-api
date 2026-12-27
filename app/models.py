"""ORM models of the ``search`` schema (RNF-10): protocol, search, debt and raw response.

Only the debt as normalized by the fetcher is stored; interest, days overdue and summary are
computed on every response from the business date (RN-5), so nothing with interest is persisted.

Relations in words: many protocols point to one search (a protocol created from the cache or from
a search in progress is linked to the existing search); a search has many debts and many raw
responses (one per fetcher attempt, JSONB). Uniqueness rules live in constraints, not in code:

* ``uq_searches_pending_plate``: a partial unique index allows a single ``PENDENTE`` search per
  plate, which resolves the race between two simultaneous queries of the same plate.
* ``ix_searches_undelivered_completed_at``: a partial index on the finished searches whose result
  nobody received yet and that were not notified; the notification sweep reads only that slice.
* ``uq_raw_responses_search_fetcher_attempt``: one raw response per search, fetcher and attempt.

The shared tables (outbox, processed events and configuration) are declared on the same metadata so
``initialize_database`` creates the whole schema in one pass.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from vehicle_debts_common.config_proxy import build_config_table
from vehicle_debts_common.contracts.enums import DebtType, SearchStatus
from vehicle_debts_common.db import JSON_DOCUMENT, create_metadata
from vehicle_debts_common.inbox import build_processed_events_table
from vehicle_debts_common.outbox import build_outbox_table

from app.domain.interest import Debt

SCHEMA_NAME = "search"

_PLATE_LENGTH = 7
_TRACE_ID_LENGTH = 32
_IDENTIFIER_LENGTH = 64
_ENUM_LENGTH = 16
_MONEY_PRECISION = 14
_MONEY_SCALE = 2
_ID_TYPE = BigInteger().with_variant(Integer(), "sqlite")  # SQLite only autoincrements INTEGER.
_PENDING_FILTER = text(f"status = '{SearchStatus.PENDENTE.value}'")
_UNDELIVERED_FILTER = text("delivered_at IS NULL AND notified_at IS NULL")


def _enum_type[E: (SearchStatus, DebtType)](enum_class: type[E]) -> Enum:
    """Column type that stores the enum value as plain text (no native PostgreSQL enum)."""

    return Enum(
        enum_class,
        native_enum=False,
        length=_ENUM_LENGTH,
        values_callable=lambda members: [member.value for member in members],
    )


class Base(DeclarativeBase):
    """Declarative base bound to the ``search`` schema."""

    metadata = create_metadata(SCHEMA_NAME)


class SearchRecord(Base):
    """A search for the debts of a plate, shared by every protocol linked to it."""

    __tablename__ = "searches"
    __table_args__ = (
        Index(
            "uq_searches_pending_plate",
            "plate",
            unique=True,
            postgresql_where=_PENDING_FILTER,
            sqlite_where=_PENDING_FILTER,
        ),
        Index(
            "ix_searches_undelivered_completed_at",
            "completed_at",
            postgresql_where=_UNDELIVERED_FILTER,
            sqlite_where=_UNDELIVERED_FILTER,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    plate: Mapped[str] = mapped_column(String(_PLATE_LENGTH))
    status: Mapped[SearchStatus] = mapped_column(_enum_type(SearchStatus))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Moment the provider answered; starts the validity of the search for payments (RN-11).
    provider_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # First moment the final result reached a client (follow-up by protocol or cache answer, RN-6).
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Moment the notification of an undelivered final result was claimed (at most once, RN-5).
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProtocolRecord(Base):
    """A protocol: one per query received, linked to a (possibly shared) search."""

    __tablename__ = "protocols"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    search_id: Mapped[UUID] = mapped_column(ForeignKey("searches.id"), index=True)
    plate: Mapped[str] = mapped_column(String(_PLATE_LENGTH))
    trace_id: Mapped[str | None] = mapped_column(String(_TRACE_ID_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DebtRecord(Base):
    """A normalized debt of a search, without interest, with the fetcher and family found."""

    __tablename__ = "debts"

    id: Mapped[int] = mapped_column(_ID_TYPE, primary_key=True, autoincrement=True)
    search_id: Mapped[UUID] = mapped_column(ForeignKey("searches.id"), index=True)
    type: Mapped[DebtType] = mapped_column(_enum_type(DebtType))
    original_amount: Mapped[Decimal] = mapped_column(Numeric(_MONEY_PRECISION, _MONEY_SCALE))
    due_date: Mapped[date] = mapped_column(Date)
    fetcher: Mapped[str] = mapped_column(String(_IDENTIFIER_LENGTH))
    family: Mapped[str] = mapped_column(String(_IDENTIFIER_LENGTH))

    def to_domain(self) -> Debt:
        """Converts the row to the pure domain debt."""

        return Debt(
            type=self.type,
            original_amount=self.original_amount,
            due_date=self.due_date,
            fetcher=self.fetcher,
            family=self.family,
        )


class RawResponseRecord(Base):
    """A raw provider response kept for audit (one per fetcher attempt)."""

    __tablename__ = "raw_responses"
    __table_args__ = (
        UniqueConstraint(
            "search_id", "fetcher", "attempt", name="uq_raw_responses_search_fetcher_attempt"
        ),
    )

    id: Mapped[int] = mapped_column(_ID_TYPE, primary_key=True, autoincrement=True)
    search_id: Mapped[UUID] = mapped_column(ForeignKey("searches.id"), index=True)
    fetcher: Mapped[str] = mapped_column(String(_IDENTIFIER_LENGTH))
    attempt: Mapped[int] = mapped_column(Integer)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # status_code, content_type and body exactly as the provider answered.
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT)


OUTBOX_TABLE = build_outbox_table(Base.metadata)
PROCESSED_EVENTS_TABLE = build_processed_events_table(Base.metadata)
CONFIG_TABLE = build_config_table(Base.metadata)
