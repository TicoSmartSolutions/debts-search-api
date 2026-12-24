"""Tests of the deadline of a search in progress."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from app.observers import SEARCH_ENTITY
from app.repository import SearchRepository
from app.services.expiry import EXPIRED_REASON, announce_expired, expire_if_overdue
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.db import SessionFactory, session_scope
from vehicle_debts_common.events_bus import DomainEvent, DomainEventPublisher, StatusChanged

from tests.factories import NOW, SEARCH_DEADLINE_SECONDS
from tests.store import SearchStore

OVERDUE = NOW + timedelta(seconds=SEARCH_DEADLINE_SECONDS + 1)
WITHIN_DEADLINE = NOW + timedelta(seconds=SEARCH_DEADLINE_SECONDS)


async def expire(session_factory: SessionFactory, search_id: UUID, now: datetime) -> bool:
    """Runs the deadline check of a search in its own committed transaction."""

    async with session_scope(session_factory) as session:
        repository = SearchRepository(session)
        search = await repository.find_search(search_id)
        assert search is not None

        return await expire_if_overdue(repository, search, now, SEARCH_DEADLINE_SECONDS)


async def test_pending_search_past_the_deadline_becomes_an_error(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Uma busca em andamento que passou do prazo é encerrada com erro e libera a placa."""

    # Arrange
    search_id = await store.add_search()

    # Act
    expired = await expire(session_factory, search_id, OVERDUE)

    # Assert
    assert expired is True
    saved = await store.get_search(search_id)
    assert (saved.status, saved.completed_at) == (SearchStatus.ERRO, OVERDUE)


async def test_pending_search_within_the_deadline_is_kept(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Uma busca em andamento que ainda está dentro do prazo continua em andamento."""

    # Arrange
    search_id = await store.add_search()

    # Act
    expired = await expire(session_factory, search_id, WITHIN_DEADLINE)

    # Assert
    assert expired is False
    assert (await store.get_search(search_id)).status == SearchStatus.PENDENTE


@pytest.mark.parametrize("final_status", [SearchStatus.CONCLUIDA, SearchStatus.ERRO])
async def test_finished_search_is_never_expired(
    session_factory: SessionFactory, store: SearchStore, final_status: SearchStatus
) -> None:
    """Uma busca que já terminou não é mexida, por mais antiga que seja."""

    # Arrange
    search_id = await store.add_search(status=final_status)

    # Act
    expired = await expire(session_factory, search_id, OVERDUE)

    # Assert
    assert expired is False
    assert (await store.get_search(search_id)).status == final_status


def test_expiry_is_announced_as_a_change_from_pending_to_error() -> None:
    """O encerramento por prazo é avisado como mudança de em andamento para erro, com o motivo."""

    # Arrange
    received: list[DomainEvent] = []
    publisher = DomainEventPublisher()
    publisher.subscribe(StatusChanged, received.append)
    search_id = uuid4()

    # Act
    announce_expired(publisher, search_id, NOW)

    # Assert
    assert received == [
        StatusChanged(
            occurred_at=NOW,
            entity=SEARCH_ENTITY,
            entity_id=str(search_id),
            from_status=SearchStatus.PENDENTE.value,
            to_status=SearchStatus.ERRO.value,
            reason=EXPIRED_REASON,
        )
    ]
