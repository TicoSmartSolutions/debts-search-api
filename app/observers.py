"""Observer of the search flow: domain events and their log subscribers (RNF-4, RNF-5).

The use cases publish events to a ``DomainEventPublisher`` and never log the outcome themselves.
Subscribers react without the publisher knowing them, and a failing subscriber never breaks the
flow (the publisher isolates it). Here the only subscribers are logs:

* ``StatusChanged`` (shared event): a search moved to ``CONCLUIDA`` or ``ERRO``.
* ``SearchAnswered``: a protocol was answered (cache use, fetchers and outcome).

Plates are always masked; nothing else that identifies a person is logged.
"""

import logging
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.events_bus import (
    DomainEvent,
    DomainEventPublisher,
    StatusChanged,
    log_status_change,
)
from vehicle_debts_common.logging import log_context
from vehicle_debts_common.plate import mask_plate

logger = logging.getLogger(__name__)

SEARCH_ENTITY = "SEARCH"


class AnswerOrigin(StrEnum):
    """Where the answer of a protocol came from."""

    CACHE = "CACHE"  # Debts served from Redis, no search requested.
    NEW_SEARCH = "NEW_SEARCH"  # This query created the search.
    REUSED_SEARCH = "REUSED_SEARCH"  # Linked to a search already in progress.
    FOLLOW_UP = "FOLLOW_UP"  # Follow-up of an existing protocol.


@dataclass(frozen=True, kw_only=True)
class SearchAnswered(DomainEvent):
    """A protocol was answered (200, 202 or 502) from the given origin."""

    protocol_id: UUID
    plate: str
    status: SearchStatus
    origin: AnswerOrigin
    debts_count: int
    fetchers: tuple[str, ...] = ()
    origin_protocol_id: UUID | None = None
    origin_trace_id: str | None = None


def log_search_answered(event: DomainEvent) -> None:
    """Subscriber: logs the outcome of a query with the masked plate.

    An answer from the cache starts a new journey, so it also logs where the data came from
    (``origin_protocol_id`` and ``origin_trace_id``): the original search can be followed.
    """

    if not isinstance(event, SearchAnswered):
        return

    fields: dict[str, object] = {
        "plate": mask_plate(event.plate),
        "status": event.status.value,
        "origin": event.origin.value,
        "cache_used": event.origin is AnswerOrigin.CACHE,
        "debts_count": event.debts_count,
        "fetchers": list(event.fetchers),
    }
    if event.origin_protocol_id is not None:
        fields["origin_protocol_id"] = str(event.origin_protocol_id)
    if event.origin_trace_id is not None:
        fields["origin_trace_id"] = event.origin_trace_id

    with log_context(protocol_id=str(event.protocol_id)):
        logger.info("search_answered", extra=fields)


def build_event_publisher() -> DomainEventPublisher:
    """Builds the publisher with the log subscribers already registered."""

    publisher = DomainEventPublisher()
    publisher.subscribe(StatusChanged, log_status_change)
    publisher.subscribe(SearchAnswered, log_search_answered)

    return publisher
