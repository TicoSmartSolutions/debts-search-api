"""Tests of the consumer of the results published by the fetchers."""

from uuid import uuid4

import pytest
from app.container import Services
from app.services.complete_search import CONSUMER_NAME
from pydantic import ValidationError
from vehicle_debts_common.contracts.enums import SearchOutcome, SearchStatus
from vehicle_debts_common.contracts.events import DEBTS_SEARCH_COMPLETED
from vehicle_debts_common.messaging.memory import InMemoryMessageBus
from vehicle_debts_common.messaging.ports import Envelope

from tests.factories import NOW, PLATE, acceptance_debts, completed_data, completed_envelope
from tests.store import SearchStore


async def test_result_published_on_the_broker_finishes_the_search(
    services: Services, broker: InMemoryMessageBus, store: SearchStore
) -> None:
    """Quando os provedores publicam o resultado, a busca em andamento é concluída com os
    débitos."""

    # Arrange
    await services.consumer.start(broker)
    search_id = await store.add_search()
    envelope = completed_envelope(completed_data(search_id))

    # Act
    await broker.publish(DEBTS_SEARCH_COMPLETED, envelope)

    # Assert
    assert (await store.get_search(search_id)).status == SearchStatus.CONCLUIDA
    assert [d.to_domain() for d in await store.list_debts(search_id)] == acceptance_debts()
    assert broker.dead_letters[CONSUMER_NAME] == []


async def test_message_delivered_twice_by_the_broker_is_applied_once(
    services: Services, broker: InMemoryMessageBus, store: SearchStore
) -> None:
    """Se o broker entrega a mesma mensagem duas vezes, o resultado é aplicado uma única vez."""

    # Arrange
    await services.consumer.start(broker)
    search_id = await store.add_search()
    envelope = completed_envelope(completed_data(search_id))

    # Act
    await broker.publish(DEBTS_SEARCH_COMPLETED, envelope)
    await broker.publish(DEBTS_SEARCH_COMPLETED, envelope)

    # Assert
    assert len(await store.list_debts(search_id)) == len(acceptance_debts())
    assert await store.processed_event_count() == 1


async def test_message_with_a_broken_payload_ends_in_the_dead_letter_queue(
    services: Services, broker: InMemoryMessageBus
) -> None:
    """Uma mensagem fora do formato combinado é rejeitada e vai para a fila de mensagens com
    problema."""

    # Arrange
    await services.consumer.start(broker)
    broken = Envelope.create(DEBTS_SEARCH_COMPLETED, {"search_id": str(uuid4())}, occurred_at=NOW)

    # Act
    await broker.publish(DEBTS_SEARCH_COMPLETED, broken)

    # Assert
    assert broker.dead_letters[CONSUMER_NAME] == [broken]


async def test_success_without_the_answer_time_ends_in_the_dead_letter_queue(
    services: Services, broker: InMemoryMessageBus, store: SearchStore
) -> None:
    """Um sucesso sem a hora da resposta do provedor é rejeitado e a busca continua em
    andamento."""

    # Arrange
    await services.consumer.start(broker)
    search_id = await store.add_search()
    inconsistent = completed_envelope(
        completed_data(search_id, status=SearchOutcome.SUCCESS, provider_responded_at=None)
    )

    # Act
    await broker.publish(DEBTS_SEARCH_COMPLETED, inconsistent)

    # Assert
    assert broker.dead_letters[CONSUMER_NAME] == [inconsistent]
    assert (await store.get_search(search_id)).status == SearchStatus.PENDENTE


async def test_handle_refuses_a_payload_that_does_not_follow_the_contract(
    services: Services,
) -> None:
    """Ao receber uma mensagem com dados incompletos, o consumidor se recusa a processá-la."""

    # Arrange
    broken = Envelope.create(DEBTS_SEARCH_COMPLETED, {"plate": PLATE}, occurred_at=NOW)

    # Act / Assert
    with pytest.raises(ValidationError):
        await services.consumer.handle(broken)
