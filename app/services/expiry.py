"""Deadline of a search in progress (section 9.4): a ``PENDENTE`` search past it becomes ``ERRO``.

The transition happens when a reader or a new query meets the stale search, and also in the
periodic sweep of ``UndeliveredNotifier``, so a search that nobody follows ends without a read
(RF-8). It is what frees the plate: while a search is ``PENDENTE`` the partial unique
index blocks a new one, so a search whose result never came would block the plate forever.
"""

from datetime import datetime
from uuid import UUID

from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.events_bus import DomainEventPublisher, StatusChanged

from app.domain.search_status import has_exceeded_deadline
from app.models import SearchRecord
from app.observers import SEARCH_ENTITY
from app.repository import SearchRepository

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
