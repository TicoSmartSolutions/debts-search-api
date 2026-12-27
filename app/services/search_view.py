"""Read side of a search: a protocol seen as one immutable view (RF-2, RF-6).

``SearchReader`` is the only place that turns a protocol into a ``SearchView``. It also applies the
deadline rule of a pending search, so every reader (follow-up and the internal endpoint) sees the
same status. It opens a short transaction per call and never holds a connection between calls.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from vehicle_debts_common.clock import Clock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.db import SessionFactory, session_scope
from vehicle_debts_common.events_bus import DomainEventPublisher
from vehicle_debts_common.tracing import join_journey

from app.config import SEARCH_DEADLINE_SECONDS
from app.domain.interest import Debt
from app.observers import AnswerOrigin, SearchAnswered
from app.repository import SearchRepository
from app.services.expiry import announce_expired, expire_if_overdue


@dataclass(frozen=True, slots=True)
class SearchView:
    """A protocol with the state of its search, as returned to every reader.

    Attributes:
        protocol_id: Protocol of this query.
        plate: Normalized plate.
        status: Status of the (possibly shared) search.
        provider_responded_at: When the provider answered; set only when ``CONCLUIDA``.
        debts: Debts without interest (empty unless ``CONCLUIDA``; a clean plate is also empty).
        newly_started: ``True`` only when the query that built this view created the search.
        origin_protocol_id: Only for an answer from the cache: first protocol of the cached
            search, the original journey (RN-8).
        origin_trace_id: Only for an answer from the cache: ``trace_id`` of that protocol.
    """

    protocol_id: UUID
    plate: str
    status: SearchStatus
    provider_responded_at: datetime | None
    debts: tuple[Debt, ...]
    newly_started: bool = False
    origin_protocol_id: UUID | None = None
    origin_trace_id: str | None = None


def announce_answered(
    publisher: DomainEventPublisher, view: SearchView, origin: AnswerOrigin, occurred_at: datetime
) -> None:
    """Publishes the outcome of a query to the observers (logs)."""

    publisher.publish(
        SearchAnswered(
            occurred_at=occurred_at,
            protocol_id=view.protocol_id,
            plate=view.plate,
            status=view.status,
            origin=origin,
            debts_count=len(view.debts),
            fetchers=tuple(sorted({debt.fetcher for debt in view.debts})),
            origin_protocol_id=view.origin_protocol_id,
            origin_trace_id=view.origin_trace_id,
        )
    )


class SearchReader:
    """Loads protocols as ``SearchView`` objects."""

    def __init__(
        self,
        session_factory: SessionFactory,
        clock: Clock,
        config: ConfigProxy,
        publisher: DomainEventPublisher,
    ) -> None:
        """Creates the reader.

        Args:
            session_factory: Factory of database sessions.
            clock: Real clock (the deadline uses ``now()``, never the business date).
            config: In-memory configuration (search deadline).
            publisher: Receives the status change when a stale search is expired.
        """

        self._session_factory = session_factory
        self._clock = clock
        self._config = config
        self._publisher = publisher

    async def load(self, protocol_id: UUID) -> SearchView | None:
        """Returns the view of a protocol, or ``None`` if it is unknown.

        A pending search past its deadline is finished as ``ERRO`` here.
        """

        now = self._clock.now()
        expired_search_id: UUID | None = None

        async with session_scope(self._session_factory) as session:
            repository = SearchRepository(session)
            found = await repository.find_protocol_with_search(protocol_id)
            if found is None:
                return None

            # Everything below (expiry, logs, the response trace) belongs to the protocol's journey.
            join_journey(found.protocol.trace_id, found.protocol.id)

            deadline = self._config.get(SEARCH_DEADLINE_SECONDS)
            if await expire_if_overdue(repository, found.search, now, deadline):
                expired_search_id = found.search.id

            debts = await self._load_debts(repository, found.search.id, found.search.status)
            view = SearchView(
                protocol_id=found.protocol.id,
                plate=found.protocol.plate,
                status=found.search.status,
                provider_responded_at=found.search.provider_responded_at,
                debts=tuple(debts),
            )

        if expired_search_id is not None:
            announce_expired(self._publisher, expired_search_id, now)

        return view

    @staticmethod
    async def _load_debts(
        repository: SearchRepository, search_id: UUID, status: SearchStatus
    ) -> list[Debt]:
        """Reads the debts only for a completed search (the other statuses have none)."""

        if status != SearchStatus.CONCLUIDA:
            return []

        return await repository.list_debts(search_id)
