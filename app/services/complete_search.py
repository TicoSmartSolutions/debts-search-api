"""Use case "receber resultado": applies a ``debts.search.completed`` event (RF-5).

Inside one transaction, together with the inbox record of the event (so a redelivery never repeats
the effect), the search is finished and the normalized debts and the raw provider responses are
stored. After the commit, a successful result goes to the cache and the status change is
published to the observers.

A result for a search that is already final (it expired as ``ERRO`` on read, or the event was
duplicated) is ignored: ``finish_search`` reports it and nothing is written or cached.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from vehicle_debts_common.clock import Clock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchOutcome, SearchStatus
from vehicle_debts_common.contracts.events import DebtsSearchCompletedData
from vehicle_debts_common.db import SessionFactory
from vehicle_debts_common.events_bus import DomainEventPublisher, StatusChanged
from vehicle_debts_common.inbox import Inbox
from vehicle_debts_common.messaging.ports import Envelope
from vehicle_debts_common.tracing import join_journey

from app.cache import CachedSearch, SearchCache
from app.config import CACHE_TTL_SECONDS
from app.domain.interest import Debt
from app.observers import SEARCH_ENTITY
from app.repository import SearchRepository

logger = logging.getLogger(__name__)

CONSUMER_NAME = "debts-search-api.debts.search.completed"
"""Queue of the consumer; also the consumer name recorded in the inbox."""

FAILED_REASON = "PROVIDERS_FAILED"


class InvalidCompletionError(ValueError):
    """The event violates the contract (e.g. a ``SUCCESS`` without ``provider_responded_at``)."""


class CompleteSearchFacade:
    """Finishes a search from the result published by the fetchers."""

    def __init__(
        self,
        session_factory: SessionFactory,
        inbox: Inbox,
        clock: Clock,
        config: ConfigProxy,
        cache: SearchCache,
        publisher: DomainEventPublisher,
    ) -> None:
        """Creates the use case with its collaborators (all replaceable by fakes)."""

        self._session_factory = session_factory
        self._inbox = inbox
        self._clock = clock
        self._config = config
        self._cache = cache
        self._publisher = publisher

    async def execute(self, envelope: Envelope, data: DebtsSearchCompletedData) -> None:
        """Applies the event once.

        Args:
            envelope: Received envelope (its ``event_id`` makes the handling idempotent).
            data: Parsed payload of the envelope.

        Raises:
            InvalidCompletionError: If the payload violates the contract (the message is
                rejected and ends in the DLQ).
        """

        completion: _Completion | None = None

        async def effect(session: AsyncSession) -> None:
            nonlocal completion
            completion = await self._finish_search(session, data)

        processed = await self._inbox.process(
            self._session_factory, CONSUMER_NAME, envelope, effect
        )
        if not processed:
            logger.info("search_event_already_processed", extra={"search_id": data.search_id})
            return

        if completion is not None:
            await self._after_commit(completion)

    async def _finish_search(
        self, session: AsyncSession, data: DebtsSearchCompletedData
    ) -> "_Completion | None":
        """Finishes the search in the open transaction; ``None`` when nothing changed."""

        status = _to_search_status(data)
        search_id = _parse_search_id(data.search_id)
        if search_id is None:
            return None

        repository = SearchRepository(session)
        search = await repository.find_search(search_id)
        if search is None:
            logger.warning("search_result_for_unknown_search", extra={"search_id": data.search_id})
            return None

        # The result belongs to the journey of the first protocol of the search; it also keeps the
        # cache write and the status change log under it.
        first_protocol = await repository.find_first_protocol(search_id)
        if first_protocol is not None:
            join_journey(first_protocol.trace_id, first_protocol.id)

        debts = _to_debts(data) if status == SearchStatus.CONCLUIDA else []
        finished = await repository.finish_search(
            search_id,
            status,
            self._clock.now(),
            provider_responded_at=data.provider_responded_at,
            debts=debts,
            raw_responses=data.raw_responses,
        )
        if not finished:
            return None

        return _Completion(search_id, search.plate, status, data.provider_responded_at, debts)

    async def _after_commit(self, completion: "_Completion") -> None:
        """Caches a successful result and tells the observers (the transaction is committed)."""

        if completion.status == SearchStatus.CONCLUIDA and completion.provider_responded_at:
            entry = CachedSearch.from_domain(
                completion.search_id, completion.provider_responded_at, completion.debts
            )
            await self._cache.put(completion.plate, entry, self._config.get(CACHE_TTL_SECONDS))

        reason = FAILED_REASON if completion.status == SearchStatus.ERRO else None
        self._publisher.publish(
            StatusChanged(
                occurred_at=self._clock.now(),
                entity=SEARCH_ENTITY,
                entity_id=str(completion.search_id),
                from_status=SearchStatus.PENDENTE.value,
                to_status=completion.status.value,
                reason=reason,
            )
        )


@dataclass(frozen=True, slots=True)
class _Completion:
    """What changed in a transaction, needed after the commit (cache and observers)."""

    search_id: UUID
    plate: str
    status: SearchStatus
    provider_responded_at: datetime | None
    debts: list[Debt]


def _to_search_status(data: DebtsSearchCompletedData) -> SearchStatus:
    """Maps the event outcome to the final search status.

    Raises:
        InvalidCompletionError: If a ``SUCCESS`` has no ``provider_responded_at``.
    """

    if data.status == SearchOutcome.FAILED:
        return SearchStatus.ERRO

    if data.provider_responded_at is None:
        raise InvalidCompletionError("A SUCCESS result must carry provider_responded_at.")

    return SearchStatus.CONCLUIDA


def _parse_search_id(raw_search_id: str) -> UUID | None:
    """Parses the search id; an id that is not a UUID cannot exist, so the event is dropped."""

    try:
        return UUID(raw_search_id)
    except ValueError:
        logger.warning("search_result_with_invalid_id")
        return None


def _to_debts(data: DebtsSearchCompletedData) -> list[Debt]:
    """Maps the found debts (without interest) to domain debts."""

    return [
        Debt(
            type=found.type,
            original_amount=found.original_amount,
            due_date=found.due_date,
            fetcher=found.fetcher,
            family=found.family,
        )
        for found in data.debts
    ]
