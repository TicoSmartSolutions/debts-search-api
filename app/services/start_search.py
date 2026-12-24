"""Use case "consultar": starts a query for a plate and answers it (RF-3).

Flow (``debts-search-api/AGENTS.md``):

1. Validate the plate.
2. Cache hit: link a **new protocol** to the cached result and answer right away.
3. Otherwise acquire the pending search of the plate. The partial unique index resolves the race
   between simultaneous queries: only the one that created it writes the ``debts.search.requested``
   event to the outbox, in the same transaction as the search and the protocol (RNF-6). The others
   link their protocol to the search in progress, without asking the providers again.
4. Long polling: wait a few seconds for the result; if it takes longer, answer with the pending
   view and the client follows the protocol.

No transaction is open during the cache calls or the long polling.
"""

import logging
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from vehicle_debts_common.clock import Clock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.contracts.events import DEBTS_SEARCH_REQUESTED, DebtsSearchRequestedData
from vehicle_debts_common.db import SessionFactory, session_scope
from vehicle_debts_common.events_bus import DomainEventPublisher
from vehicle_debts_common.messaging.ports import Envelope
from vehicle_debts_common.outbox import OutboxWriter
from vehicle_debts_common.plate import InvalidPlateError, validate_plate
from vehicle_debts_common.tracing import current_trace_context

from app.cache import CachedSearch, SearchCache
from app.config import SEARCH_DEADLINE_SECONDS
from app.errors import InvalidPlateApiError
from app.observers import AnswerOrigin
from app.repository import SearchAcquisition, SearchRepository
from app.services.expiry import announce_expired, expire_if_overdue
from app.services.long_poll import LongPoller
from app.services.search_view import SearchView, announce_answered

logger = logging.getLogger(__name__)


class StartSearchFacade:
    """Creates the protocol of a query and answers it from the cache, a new or a shared search."""

    def __init__(
        self,
        session_factory: SessionFactory,
        clock: Clock,
        config: ConfigProxy,
        cache: SearchCache,
        outbox: OutboxWriter,
        poller: LongPoller,
        publisher: DomainEventPublisher,
    ) -> None:
        """Creates the use case with its collaborators (all replaceable by fakes)."""

        self._session_factory = session_factory
        self._clock = clock
        self._config = config
        self._cache = cache
        self._outbox = outbox
        self._poller = poller
        self._publisher = publisher

    async def execute(self, raw_plate: str) -> SearchView:
        """Starts a query and returns its view (final, or pending after the long polling).

        Args:
            raw_plate: Plate as received (any case, with or without hyphen).

        Raises:
            InvalidPlateApiError: If the plate has an invalid format.
        """

        plate = _validate_plate(raw_plate)

        cached = await self._cache.get(plate)
        if cached is not None:
            view = await self._answer_from_cache(plate, cached)
            if view is not None:
                self._announce(view, AnswerOrigin.CACHE)
                return view

        return await self._start_or_join_search(plate)

    async def _answer_from_cache(self, plate: str, cached: CachedSearch) -> SearchView | None:
        """Links a new protocol to the cached search; ``None`` if the entry is not usable.

        The database is the source of truth: an entry that points to a search that does not exist
        (e.g. the database was recreated) or is not a completed search of this plate is ignored.
        """

        protocol_id = uuid4()
        async with session_scope(self._session_factory) as session:
            repository = SearchRepository(session)
            search = await repository.find_search(cached.search_id)
            if search is None or search.plate != plate or search.status != SearchStatus.CONCLUIDA:
                logger.warning("cache_entry_stale", extra={"search_id": str(cached.search_id)})
                return None

            await repository.add_protocol(
                protocol_id, search.id, plate, _current_trace_id(), self._clock.now()
            )

        return SearchView(
            protocol_id=protocol_id,
            plate=plate,
            status=SearchStatus.CONCLUIDA,
            provider_responded_at=cached.provider_responded_at,
            debts=tuple(cached.to_domain_debts()),
        )

    async def _start_or_join_search(self, plate: str) -> SearchView:
        """Creates (or joins) the pending search, then waits for its result."""

        protocol_id = uuid4()
        now = self._clock.now()
        expired_search_ids: list[UUID] = []

        async with session_scope(self._session_factory) as session:
            repository = SearchRepository(session)
            acquisition = await self._acquire_search(repository, plate, now, expired_search_ids)
            await repository.add_protocol(
                protocol_id, acquisition.search.id, plate, _current_trace_id(), now
            )
            if acquisition.created:
                await self._request_search(session, acquisition.search.id, protocol_id, plate)

        for search_id in expired_search_ids:
            announce_expired(self._publisher, search_id, now)

        view = await self._poller.wait(protocol_id)
        if view is None:
            raise RuntimeError("The protocol vanished right after its creation.")

        origin = AnswerOrigin.NEW_SEARCH if acquisition.created else AnswerOrigin.REUSED_SEARCH
        self._announce(view, origin)

        return view

    async def _acquire_search(
        self,
        repository: SearchRepository,
        plate: str,
        now: datetime,
        expired_search_ids: list[UUID],
    ) -> SearchAcquisition:
        """Gets the pending search of the plate, replacing one that is past its deadline.

        A stale pending search (its result never came) is finished as ``ERRO`` first, because it
        would otherwise keep the plate blocked by the unique index.

        ``expire_if_overdue`` waits on the row lock, so when a concurrent query expires the same
        search first, this one reloads it as ``ERRO`` and gets ``False``. The search is dead either
        way, so the pending search is acquired again; the expiry is announced only when this call
        was the one that made it.
        """

        acquisition = await repository.acquire_pending_search(plate, uuid4(), now)
        if acquisition.created:
            return acquisition

        deadline = self._config.get(SEARCH_DEADLINE_SECONDS)
        expired_here = await expire_if_overdue(repository, acquisition.search, now, deadline)
        if expired_here:
            expired_search_ids.append(acquisition.search.id)

        if not expired_here and acquisition.search.status != SearchStatus.ERRO:
            return acquisition

        return await repository.acquire_pending_search(plate, uuid4(), now)

    async def _request_search(
        self, session: AsyncSession, search_id: UUID, protocol_id: UUID, plate: str
    ) -> None:
        """Writes ``debts.search.requested`` to the outbox, routed by the protocol."""

        data = DebtsSearchRequestedData(
            search_id=str(search_id), protocol_id=str(protocol_id), plate=plate
        )
        envelope = Envelope.create(
            DEBTS_SEARCH_REQUESTED, data.to_data(), occurred_at=self._clock.now()
        )
        await self._outbox.add(session, DEBTS_SEARCH_REQUESTED, envelope, str(protocol_id))

    def _announce(self, view: SearchView, origin: AnswerOrigin) -> None:
        """Publishes the outcome of the query to the observers (logs)."""

        announce_answered(self._publisher, view, origin, self._clock.now())


def _validate_plate(raw_plate: str) -> str:
    """Normalizes and validates the plate, translating the library error to an API error."""

    try:
        return validate_plate(raw_plate)
    except InvalidPlateError as error:
        raise InvalidPlateApiError from error


def _current_trace_id() -> str | None:
    """Returns the trace id of the current request, stored on the protocol (RNF-5)."""

    context = current_trace_context()

    return context.trace_id if context is not None else None
