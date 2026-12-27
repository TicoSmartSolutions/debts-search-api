"""Deadline of a search in progress (section 9.4): a ``PENDENTE`` search past it becomes ``ERRO``.

The transition happens when a reader or a new query meets the stale search, and also in the
periodic sweep of ``UndeliveredNotifier``, so a search that nobody follows ends without a read
(RF-8). It is what frees the plate: while a search is ``PENDENTE`` the partial unique
index blocks a new one, so a search whose result never came would block the plate forever.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.events_bus import DomainEventPublisher, StatusChanged

from app.domain.search_status import has_exceeded_deadline
from app.models import SearchRecord
from app.observers import SEARCH_ENTITY
from app.repository import SearchRepository
from app.services.journey import Journey, journey_scope

EXPIRED_REASON = "DEADLINE_EXCEEDED"


async def expire_if_overdue(
    repository: SearchRepository,
    search: SearchRecord,
    now: datetime,
    deadline_seconds: int,
) -> bool:
    """Finishes the search as ``ERRO`` when it is pending and past its deadline.

    The change is flushed in the caller's transaction (the caller commits). ``finish_search``
    locks the row, so a result that arrives at the same time wins or loses cleanly.

    Args:
        repository: Repository bound to the caller's session.
        search: The search to check.
        now: Current real instant.
        deadline_seconds: Search deadline from the configuration.

    Returns:
        ``True`` only when this call moved the search to ``ERRO``.
    """

    if search.status != SearchStatus.PENDENTE:
        return False

    if not has_exceeded_deadline(search.created_at, now, deadline_seconds):
        return False

    return await repository.finish_search(search.id, SearchStatus.ERRO, now)


def announce_expired(publisher: DomainEventPublisher, search_id: UUID, now: datetime) -> None:
    """Publishes the status change of a search expired by ``expire_if_overdue`` (after commit)."""

    publisher.publish(
        StatusChanged(
            occurred_at=now,
            entity=SEARCH_ENTITY,
            entity_id=str(search_id),
            from_status=SearchStatus.PENDENTE.value,
            to_status=SearchStatus.ERRO.value,
            reason=EXPIRED_REASON,
        )
    )


@dataclass(frozen=True, slots=True)
class ExpiredSearch:
    """A search expired by someone else's work, with the journey of its first protocol."""

    search_id: UUID
    journey: Journey


async def expire_with_journey(
    repository: SearchRepository,
    search: SearchRecord,
    now: datetime,
    deadline_seconds: int,
) -> ExpiredSearch | None:
    """Like ``expire_if_overdue``, also reading the journey the expiry must be logged under.

    Use it when the caller is not answering a protocol of the expired search (a new query or the
    notifier sweep), so the log line is not written under an unrelated trace.

    Returns:
        The expired search, or ``None`` when this call did not move it to ``ERRO``.
    """

    if not await expire_if_overdue(repository, search, now, deadline_seconds):
        return None

    first_protocol = await repository.find_first_protocol(search.id)

    return ExpiredSearch(search.id, Journey.of(first_protocol))


def announce_expired_in_journey(
    publisher: DomainEventPublisher, expired: ExpiredSearch, now: datetime
) -> None:
    """Publishes the status change of an expired search inside its own journey (after commit)."""

    with journey_scope(expired.journey):
        announce_expired(publisher, expired.search_id, now)
