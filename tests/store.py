"""Direct database access for the tests: seeds rows and reads what the code under test wrote."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID, uuid4

from app.domain.interest import Debt
from app.models import (
    OUTBOX_TABLE,
    PROCESSED_EVENTS_TABLE,
    DebtRecord,
    ProtocolRecord,
    RawResponseRecord,
    SearchRecord,
)
from sqlalchemy import select
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.db import SessionFactory, session_scope

from tests.factories import NOW, PLATE, PROVIDER_RESPONDED_AT, acceptance_debts


def _completion(
    status: SearchStatus, created_at: datetime, completed_at: datetime | None
) -> datetime | None:
    """Completion instant of a seeded search: none while pending, otherwise as given."""

    if status == SearchStatus.PENDENTE:
        return None

    return completed_at or created_at


class SearchStore:
    """Seeds and reads the ``search`` schema through its own short transactions."""

    def __init__(self, session_factory: SessionFactory) -> None:
        """Creates the store on top of the test database."""

        self._session_factory = session_factory

    async def add_search(
        self,
        plate: str = PLATE,
        status: SearchStatus = SearchStatus.PENDENTE,
        created_at: datetime = NOW,
        provider_responded_at: datetime | None = None,
        completed_at: datetime | None = None,
        delivered_at: datetime | None = None,
    ) -> UUID:
        """Inserts a search and returns its id (a final search completes at ``completed_at``,
        or at ``created_at`` when it is not given)."""

        search_id = uuid4()
        async with session_scope(self._session_factory) as session:
            session.add(
                SearchRecord(
                    id=search_id,
                    plate=plate,
                    status=status,
                    created_at=created_at,
                    completed_at=_completion(status, created_at, completed_at),
                    provider_responded_at=provider_responded_at,
                    delivered_at=delivered_at,
                )
            )

        return search_id

    async def add_protocol(
        self, search_id: UUID, plate: str = PLATE, trace_id: str | None = None
    ) -> UUID:
        """Inserts a protocol linked to the search and returns its id."""

        protocol_id = uuid4()
        async with session_scope(self._session_factory) as session:
            session.add(
                ProtocolRecord(
                    id=protocol_id,
                    search_id=search_id,
                    plate=plate,
                    trace_id=trace_id,
                    created_at=NOW,
                )
            )

        return protocol_id

    async def add_debts(self, search_id: UUID, debts: Sequence[Debt]) -> None:
        """Inserts the debts of a search, in order."""

        async with session_scope(self._session_factory) as session:
            for debt in debts:
                session.add(
                    DebtRecord(
                        search_id=search_id,
                        type=debt.type,
                        original_amount=debt.original_amount,
                        due_date=debt.due_date,
                        fetcher=debt.fetcher,
                        family=debt.family,
                    )
                )

    async def add_completed_search(
        self,
        plate: str = PLATE,
        debts: Sequence[Debt] | None = None,
        completed_at: datetime | None = None,
    ) -> tuple[UUID, UUID]:
        """Inserts a ``CONCLUIDA`` search with its debts and one protocol.

        Returns:
            The ids ``(search_id, protocol_id)``.
        """

        search_id = await self.add_search(
            plate,
            SearchStatus.CONCLUIDA,
            provider_responded_at=PROVIDER_RESPONDED_AT,
            completed_at=completed_at,
        )
        await self.add_debts(search_id, acceptance_debts() if debts is None else debts)
        protocol_id = await self.add_protocol(search_id, plate)

        return search_id, protocol_id

    async def get_search(self, search_id: UUID) -> SearchRecord:
        """Returns a search that must exist."""

        async with session_scope(self._session_factory) as session:
            search = await session.get(SearchRecord, search_id)

        assert search is not None
        return search

    async def list_searches(self, plate: str = PLATE) -> list[SearchRecord]:
        """Returns the searches of a plate, oldest first (by creation, then id)."""

        statement = (
            select(SearchRecord)
            .where(SearchRecord.plate == plate)
            .order_by(SearchRecord.created_at, SearchRecord.id)
        )
        async with session_scope(self._session_factory) as session:
            return list((await session.execute(statement)).scalars())

    async def list_protocols(self) -> list[ProtocolRecord]:
        """Returns every protocol."""

        async with session_scope(self._session_factory) as session:
            return list((await session.execute(select(ProtocolRecord))).scalars())

    async def list_debts(self, search_id: UUID) -> list[DebtRecord]:
        """Returns the debt rows of a search, in insertion order."""

        statement = (
            select(DebtRecord).where(DebtRecord.search_id == search_id).order_by(DebtRecord.id)
        )
        async with session_scope(self._session_factory) as session:
            return list((await session.execute(statement)).scalars())

    async def list_raw_responses(self, search_id: UUID) -> list[RawResponseRecord]:
        """Returns the raw responses of a search."""

        statement = select(RawResponseRecord).where(RawResponseRecord.search_id == search_id)
        async with session_scope(self._session_factory) as session:
            return list((await session.execute(statement)).scalars())

    async def outbox_rows(self) -> list[dict[str, object]]:
        """Returns every outbox row as a dict, in order."""

        async with session_scope(self._session_factory) as session:
            result = await session.execute(select(OUTBOX_TABLE).order_by(OUTBOX_TABLE.c.id))

            return [dict(row) for row in result.mappings()]

    async def processed_event_count(self) -> int:
        """Returns how many events the inbox recorded."""

        async with session_scope(self._session_factory) as session:
            result = await session.execute(select(PROCESSED_EVENTS_TABLE))

            return len(result.all())
