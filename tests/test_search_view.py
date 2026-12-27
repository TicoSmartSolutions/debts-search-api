"""Tests of the read side of a search (the protocol seen as one view)."""

from datetime import timedelta
from uuid import uuid4

from app.observers import AnswerOrigin, SearchAnswered
from app.services.expiry import EXPIRED_REASON
from app.services.search_view import SearchReader, SearchView, announce_answered
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.events_bus import DomainEvent, DomainEventPublisher, StatusChanged

from tests.conftest import MutableNow
from tests.factories import (
    NOW,
    OTHER_PLATE,
    PLATE,
    PROVIDER_RESPONDED_AT,
    SEARCH_DEADLINE_SECONDS,
    acceptance_debts,
)
from tests.store import SearchStore

PAST_DEADLINE_SECONDS = SEARCH_DEADLINE_SECONDS + 1


async def test_unknown_protocol_has_no_view(reader: SearchReader) -> None:
    """Um protocolo que não existe não tem consulta para mostrar."""

    # Act
    view = await reader.load(uuid4())

    # Assert
    assert view is None


async def test_completed_search_is_seen_with_its_debts_and_answer_time(
    reader: SearchReader, store: SearchStore
) -> None:
    """Quem consulta um protocolo de busca concluída vê a placa, os débitos e a hora da
    resposta."""

    # Arrange
    _, protocol_id = await store.add_completed_search()

    # Act
    view = await reader.load(protocol_id)

    # Assert
    assert view == SearchView(
        protocol_id=protocol_id,
        plate=PLATE,
        status=SearchStatus.CONCLUIDA,
        provider_responded_at=PROVIDER_RESPONDED_AT,
        debts=tuple(acceptance_debts()),
    )


async def test_completed_search_of_a_clean_plate_has_no_debts(
    reader: SearchReader, store: SearchStore
) -> None:
    """Uma placa sem débitos tem consulta concluída, com a hora da resposta e sem nenhum
    débito."""

    # Arrange
    _, protocol_id = await store.add_completed_search(OTHER_PLATE, debts=[])

    # Act
    view = await reader.load(protocol_id)

    # Assert
    assert view is not None
    assert (view.status, view.debts) == (SearchStatus.CONCLUIDA, ())
    assert view.provider_responded_at == PROVIDER_RESPONDED_AT


async def test_two_protocols_of_the_same_search_see_the_same_result(
    reader: SearchReader, store: SearchStore
) -> None:
    """Dois protocolos ligados à mesma busca enxergam o mesmo resultado."""

    # Arrange
    search_id, first_protocol = await store.add_completed_search()
    second_protocol = await store.add_protocol(search_id)

    # Act
    first = await reader.load(first_protocol)
    second = await reader.load(second_protocol)

    # Assert
    assert first is not None
    assert second is not None
    assert first.protocol_id != second.protocol_id
    assert first.debts == second.debts


async def test_pending_search_within_the_deadline_is_shown_as_pending(
    reader: SearchReader, store: SearchStore, events: list[DomainEvent]
) -> None:
    """Uma busca ainda dentro do prazo aparece como em andamento, sem débitos e sem aviso."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)

    # Act
    view = await reader.load(protocol_id)

    # Assert
    assert view is not None
    assert (view.status, view.debts, view.provider_responded_at) == (
        SearchStatus.PENDENTE,
        (),
        None,
    )
    assert events == []


async def test_pending_search_past_the_deadline_is_shown_as_error_and_announced_once(
    reader: SearchReader,
    store: SearchStore,
    now_provider: MutableNow,
    events: list[DomainEvent],
) -> None:
    """Uma busca que passou do prazo vira erro ao ser consultada, e a mudança é avisada uma só
    vez."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)
    now_provider.value = NOW + timedelta(seconds=PAST_DEADLINE_SECONDS)

    # Act
    first = await reader.load(protocol_id)
    second = await reader.load(protocol_id)

    # Assert
    assert first is not None
    assert second is not None
    assert first.status == second.status == SearchStatus.ERRO
    assert (await store.get_search(search_id)).status == SearchStatus.ERRO
    assert len(events) == 1
    assert isinstance(events[0], StatusChanged)
    assert (events[0].entity_id, events[0].reason) == (str(search_id), EXPIRED_REASON)


async def test_failed_search_is_shown_as_error_without_debts(
    reader: SearchReader, store: SearchStore, events: list[DomainEvent]
) -> None:
    """Uma busca que falhou aparece como erro, sem débitos e sem novo aviso de prazo."""

    # Arrange
    search_id = await store.add_search(status=SearchStatus.ERRO)
    protocol_id = await store.add_protocol(search_id)

    # Act
    view = await reader.load(protocol_id)

    # Assert
    assert view is not None
    assert (view.status, view.debts) == (SearchStatus.ERRO, ())
    assert events == []


def test_answer_is_announced_with_its_origin_and_the_fetchers_used() -> None:
    """A resposta dada ao cliente é avisada com a origem e os provedores que acharam os
    débitos."""

    # Arrange
    received: list[DomainEvent] = []
    publisher = DomainEventPublisher()
    publisher.subscribe(SearchAnswered, received.append)
    view = SearchView(
        protocol_id=uuid4(),
        plate=PLATE,
        status=SearchStatus.CONCLUIDA,
        provider_responded_at=PROVIDER_RESPONDED_AT,
        debts=tuple(acceptance_debts()),
    )

    # Act
    announce_answered(publisher, view, AnswerOrigin.CACHE, NOW)

    # Assert
    assert received == [
        SearchAnswered(
            occurred_at=NOW,
            protocol_id=view.protocol_id,
            plate=PLATE,
            status=SearchStatus.CONCLUIDA,
            origin=AnswerOrigin.CACHE,
            debts_count=2,
            fetchers=("provider-a",),
        )
    ]
