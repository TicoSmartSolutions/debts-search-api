"""Use case "consultar": starts a query for a plate and answers it (RF-3).

Flow (``debts-search-api/AGENTS.md``):

1. Validate the plate.
2. Cache hit: link a **new protocol** to the cached result, mark the search as delivered (RN-6)
   and answer right away.
3. Otherwise acquire the pending search of the plate. The partial unique index resolves the race
   between simultaneous queries: only the one that created it creates the protocol and writes the
   ``debts.search.requested`` event to the outbox, in the same transaction as the search (RNF-6).
   The others answer with the **first protocol** of the search in progress (RN-8), creating
   neither a protocol nor an event, and join that protocol's journey (its stored ``trace_id``).
4. Answer right away with the pending view; the client follows the protocol (it never waits for
   the providers).

No transaction is open during the cache calls.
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
from vehicle_debts_common.tracing import current_trace_context, join_journey

from app.cache import CachedSearch, SearchCache
from app.config import SEARCH_DEADLINE_SECONDS
from app.errors import InvalidPlateApiError
from app.models import ProtocolRecord
from app.observers import AnswerOrigin
from app.repository import SearchAcquisition, SearchAcquisitionError, SearchRepository
from app.services.expiry import ExpiredSearch, announce_expired_in_journey, expire_with_journey
from app.services.search_view import SearchView, announce_answered

logger = logging.getLogger(__name__)


class StartSearchFacade:
    """Answers a query from the cache, or starts (or joins) the search and returns its protocol."""

    def __init__(
        self,
        session_factory: SessionFactory,
        clock: Clock,
        config: ConfigProxy,
        cache: SearchCache,
        outbox: OutboxWriter,
        publisher: DomainEventPublisher,
    ) -> None:
        """Creates the use case with its collaborators (all replaceable by fakes)."""

        self._session_factory = session_factory
        self._clock = clock
        self._config = config
        self._cache = cache
        self._outbox = outbox
        self._publisher = publisher

    async def execute(self, raw_plate: str) -> SearchView:
        """Starts a query and returns its view (complete from the cache, otherwise pending).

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
        trace_id = _current_trace_id()
        async with session_scope(self._session_factory) as session:
            repository = SearchRepository(session)
            search = await repository.find_search(cached.search_id)
            if search is None or search.plate != plate or search.status != SearchStatus.CONCLUIDA:
                logger.warning("cache_entry_stale", extra={"search_id": str(cached.search_id)})
                return None

            origin = await repository.find_first_protocol(search.id)
            now = self._clock.now()
            await repository.add_protocol(protocol_id, search.id, plate, trace_id, now)
            # The cached result is delivered right here, so the notifier must not announce it.
            await repository.mark_delivered_by_protocol(protocol_id, now)

        # A cached answer is a new journey (RN-8): it keeps this request's trace and learns its
        # protocol, which the response headers carry back to the gateway.
        join_journey(trace_id, protocol_id)

        return SearchView(
            protocol_id=protocol_id,
            plate=plate,
            status=SearchStatus.CONCLUIDA,
            provider_responded_at=cached.provider_responded_at,
            debts=tuple(cached.to_domain_debts()),
            origin_protocol_id=origin.id if origin is not None else None,
            origin_trace_id=origin.trace_id if origin is not None else None,
        )

    async def _start_or_join_search(self, plate: str) -> SearchView:
        """Creates the pending search, or joins the one in progress, and answers without waiting.

        A new search gets a new protocol and its journey is this request's trace; a search already
        in progress answers with its first protocol and joins that protocol's journey, without
        creating a protocol or an event (RN-8).
        """

        new_protocol_id = uuid4()
        trace_id = _current_trace_id()
        now = self._clock.now()
        expired_searches: list[ExpiredSearch] = []

        async with session_scope(self._session_factory) as session:
            repository = SearchRepository(session)
            acquisition = await self._acquire_search(repository, plate, now, expired_searches)
            if acquisition.created:
                protocol_id = new_protocol_id
                await repository.add_protocol(
                    protocol_id, acquisition.search.id, plate, trace_id, now
                )
                join_journey(trace_id, protocol_id)
                await self._request_search(session, acquisition.search.id, protocol_id, plate)
            else:
                first_protocol = await self._first_protocol(repository, acquisition.search.id)
                protocol_id = first_protocol.id
                join_journey(first_protocol.trace_id, protocol_id)

        for expired in expired_searches:
            announce_expired_in_journey(self._publisher, expired, now)

        view = SearchView(
            protocol_id=protocol_id,
            plate=plate,
            status=SearchStatus.PENDENTE,
            provider_responded_at=None,
            debts=(),
            newly_started=acquisition.created,
        )
        origin = AnswerOrigin.NEW_SEARCH if acquisition.created else AnswerOrigin.REUSED_SEARCH
        self._announce(view, origin)

        return view

    @staticmethod
    async def _first_protocol(repository: SearchRepository, search_id: UUID) -> ProtocolRecord:
        """Returns the protocol that started a search in progress.

        Raises:
            SearchAcquisitionError: If the search has no protocol (it is created together with
                its first protocol, so this should not happen).
        """

        protocol = await repository.find_first_protocol(search_id)
        if protocol is None:
            raise SearchAcquisitionError("The pending search has no protocol.")

        return protocol

    async def _acquire_search(
        self,
        repository: SearchRepository,
        plate: str,
        now: datetime,
        expired_searches: list[ExpiredSearch],
    ) -> SearchAcquisition:
        """Gets the pending search of the plate, replacing one that is past its deadline.

        A stale pending search (its result never came) is finished as ``ERRO`` first, because it
        would otherwise keep the plate blocked by the unique index.

        ``expire_with_journey`` waits on the row lock, so when a concurrent query expires the same
        search first, this one reloads it as ``ERRO`` and gets ``None``. The search is dead either
        way, so the pending search is acquired again; the expiry is announced only when this call
        was the one that made it.
        """

        acquisition = await repository.acquire_pending_search(plate, uuid4(), now)
        if acquisition.created:
            return acquisition

        deadline = self._config.get(SEARCH_DEADLINE_SECONDS)
        expired = await expire_with_journey(repository, acquisition.search, now, deadline)
        if expired is not None:
            expired_searches.append(expired)

        if expired is None and acquisition.search.status != SearchStatus.ERRO:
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
