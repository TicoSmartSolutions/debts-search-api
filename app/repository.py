"""Persistence of searches, protocols, debts and raw responses (session-bound repository).

The repository never commits: the caller (a use-case Facade) owns the transaction, so it can write
the state and the outbox event atomically (RNF-6) and never holds a transaction open during
external calls. Instances are cheap: build one per session.

Typical flows (used by the use cases of T-19):

* New query: ``acquire_pending_search`` then ``add_protocol``; publish ``debts.search.requested``
  through the outbox only when ``SearchAcquisition.created`` is ``True``.
* Result received: ``finish_search``; ``False`` means the search was already final (late or
  duplicated result) and must be ignored.
* Reading a protocol: ``find_protocol_with_search`` and, if ``CONCLUIDA``, ``list_debts``.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.contracts.events import RawResponse
from vehicle_debts_common.db import insert_ignore_conflicts

from app.domain.interest import Debt
from app.domain.search_status import can_transition, is_final
from app.models import DebtRecord, ProtocolRecord, RawResponseRecord, SearchRecord

logger = logging.getLogger(__name__)

_MAX_ACQUIRE_ATTEMPTS = 3
_RAW_PAYLOAD_EXCLUDED_FIELDS = {"fetcher", "attempt", "received_at"}  # Stored as columns.


class SearchNotFoundError(LookupError):
    """Raised when a search id does not exist."""


class SearchAcquisitionError(RuntimeError):
    """Raised when a pending search could be neither created nor found (should not happen)."""


@dataclass(frozen=True, slots=True)
class SearchAcquisition:
    """Result of ``acquire_pending_search``.

    Attributes:
        search: The pending search (new or already in progress).
        created: ``True`` when this call created it, so the caller must request the search.
    """

    search: SearchRecord
    created: bool


@dataclass(frozen=True, slots=True)
class ProtocolWithSearch:
    """A protocol together with the search it is linked to."""

    protocol: ProtocolRecord
    search: SearchRecord


class SearchRepository:
    """Reads and writes the ``search`` schema through one session."""

    def __init__(self, session: AsyncSession) -> None:
        """Creates the repository.

        Args:
            session: Session whose transaction is controlled by the caller.
        """

        self._session = session

    async def acquire_pending_search(
        self, plate: str, search_id: UUID, created_at: datetime
    ) -> SearchAcquisition:
        """Creates a ``PENDENTE`` search for the plate, or returns the one already in progress.

        The partial unique index decides the race between simultaneous queries: the loser's
        insert is ignored and it reads the winner's search, so only one caller gets
        ``created=True``.

        Args:
            plate: Normalized plate.
            search_id: Id to use when the search is created.
            created_at: Creation instant (real time, timezone-aware).

        Raises:
            SearchAcquisitionError: If the search kept appearing and disappearing between the
                insert and the read (extremely unlikely).
        """

        for _ in range(_MAX_ACQUIRE_ATTEMPTS):
            if await self._insert_pending_search(plate, search_id, created_at):
                return SearchAcquisition(await self._get_required_search(search_id), True)

            pending = await self.find_pending_search(plate)
            if pending is not None:
                return SearchAcquisition(pending, False)

        raise SearchAcquisitionError("Could not acquire a pending search.")

    async def find_pending_search(self, plate: str) -> SearchRecord | None:
        """Returns the search in progress of the plate, if any (at most one by the index)."""

        statement = select(SearchRecord).where(
            SearchRecord.plate == plate, SearchRecord.status == SearchStatus.PENDENTE
        )

        return (await self._session.execute(statement)).scalar_one_or_none()

    async def find_search(self, search_id: UUID, *, lock: bool = False) -> SearchRecord | None:
        """Returns a search by id.

        Args:
            search_id: Search id.
            lock: ``True`` takes a row lock (``FOR UPDATE``) until the transaction ends and
                reloads the row; use it before changing the status.
        """

        statement = select(SearchRecord).where(SearchRecord.id == search_id)
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)

        return (await self._session.execute(statement)).scalar_one_or_none()

    async def add_protocol(
        self,
        protocol_id: UUID,
        search_id: UUID,
        plate: str,
        trace_id: str | None,
        created_at: datetime,
    ) -> ProtocolRecord:
        """Creates a protocol linked to a search (flushed, not committed)."""

        protocol = ProtocolRecord(
            id=protocol_id,
            search_id=search_id,
            plate=plate,
            trace_id=trace_id,
            created_at=created_at,
        )
        self._session.add(protocol)
        await self._session.flush()

        return protocol

    async def find_protocol_with_search(self, protocol_id: UUID) -> ProtocolWithSearch | None:
        """Returns a protocol and its search in one query, or ``None`` if it is unknown."""

        statement = (
            select(ProtocolRecord, SearchRecord)
            .join(SearchRecord, SearchRecord.id == ProtocolRecord.search_id)
            .where(ProtocolRecord.id == protocol_id)
        )
        row = (await self._session.execute(statement)).first()
        if row is None:
            return None

        return ProtocolWithSearch(protocol=row[0], search=row[1])

    async def list_debts(self, search_id: UUID) -> list[Debt]:
        """Returns the debts of a search as domain objects, in insertion order."""

        statement = (
            select(DebtRecord).where(DebtRecord.search_id == search_id).order_by(DebtRecord.id)
        )
        records = (await self._session.execute(statement)).scalars()

        return [record.to_domain() for record in records]

    async def finish_search(
        self,
        search_id: UUID,
        status: SearchStatus,
        finished_at: datetime,
        provider_responded_at: datetime | None = None,
        debts: Sequence[Debt] = (),
        raw_responses: Sequence[RawResponse] = (),
    ) -> bool:
        """Moves a ``PENDENTE`` search to ``CONCLUIDA`` or ``ERRO`` and stores what came with it.

        The search row is locked, so concurrent consumers and readers (e.g. the deadline check)
        decide the final status once.

        Args:
            search_id: Search id.
            status: Final status (``CONCLUIDA`` or ``ERRO``).
            finished_at: Completion instant (real time, timezone-aware).
            provider_responded_at: When the provider answered; required for ``CONCLUIDA``.
            debts: Debts without interest (only for ``CONCLUIDA``; empty means a clean plate).
            raw_responses: Raw provider responses to keep for audit.

        Returns:
            ``True`` if the search was finished now; ``False`` if it was already final (a late or
            duplicated result), in which case nothing is written.

        Raises:
            ValueError: If the status is not final, ``CONCLUIDA`` lacks ``provider_responded_at``
                or ``ERRO`` carries debts.
            SearchNotFoundError: If the search does not exist.
        """

        self._validate_outcome(status, provider_responded_at, debts)

        search = await self.find_search(search_id, lock=True)
        if search is None:
            raise SearchNotFoundError(str(search_id))

        if not can_transition(search.status, status):
            logger.info(
                "Search already final; result ignored.",
                extra={"search_id": str(search_id), "current_status": search.status.value},
            )
            return False

        search.status = status
        search.completed_at = finished_at
        search.provider_responded_at = provider_responded_at
        self._session.add_all(self._to_debt_records(search_id, debts))
        self._session.add_all(self._to_raw_response_records(search_id, raw_responses))
        await self._session.flush()

        return True

    async def _insert_pending_search(
        self, plate: str, search_id: UUID, created_at: datetime
    ) -> bool:
        """Inserts a pending search; ``False`` when the unique index says one already exists."""

        return await insert_ignore_conflicts(
            self._session,
            SearchRecord.__table__,
            {
                "id": search_id,
                "plate": plate,
                "status": SearchStatus.PENDENTE,
                "created_at": created_at,
            },
        )

    async def _get_required_search(self, search_id: UUID) -> SearchRecord:
        """Returns a search that must exist (it was just inserted by this transaction)."""

        search = await self.find_search(search_id)
        if search is None:
            raise SearchNotFoundError(str(search_id))

        return search

    @staticmethod
    def _validate_outcome(
        status: SearchStatus, provider_responded_at: datetime | None, debts: Sequence[Debt]
    ) -> None:
        """Checks that the arguments of ``finish_search`` describe a valid final outcome."""

        if not is_final(status):
            raise ValueError(f"{status} is not a final search status.")

        if status == SearchStatus.CONCLUIDA and provider_responded_at is None:
            raise ValueError("provider_responded_at is required for a completed search.")

        if status == SearchStatus.ERRO and debts:
            raise ValueError("A failed search cannot carry debts.")

    @staticmethod
    def _to_debt_records(search_id: UUID, debts: Sequence[Debt]) -> list[DebtRecord]:
        """Maps domain debts to rows (original amount only, never interest)."""

        return [
            DebtRecord(
                search_id=search_id,
                type=debt.type,
                original_amount=debt.original_amount,
                due_date=debt.due_date,
                fetcher=debt.fetcher,
                family=debt.family,
            )
            for debt in debts
        ]

    @staticmethod
    def _to_raw_response_records(
        search_id: UUID, raw_responses: Sequence[RawResponse]
    ) -> list[RawResponseRecord]:
        """Maps raw responses to rows, keeping the audit body in the JSONB payload."""

        return [
            RawResponseRecord(
                search_id=search_id,
                fetcher=raw.fetcher,
                attempt=raw.attempt,
                received_at=raw.received_at,
                payload=raw.model_dump(mode="json", exclude=_RAW_PAYLOAD_EXCLUDED_FIELDS),
            )
            for raw in raw_responses
        ]
