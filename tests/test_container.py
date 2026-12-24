"""Tests of the composition root: the use cases wired on the configuration and the broker."""

from decimal import Decimal

import pytest
from app.config import MULTA_RATE_PER_DAY
from app.container import OUTBOX_POLL_INTERVAL_SECONDS, Services
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.contracts.events import DEBTS_SEARCH_COMPLETED
from vehicle_debts_common.messaging.memory import InMemoryMessageBus

from tests.conftest import SetConfig
from tests.factories import completed_data, completed_envelope
from tests.helpers import records_named
from tests.store import SearchStore

HALF_MULTA_RATE = Decimal("0.005")
MULTA_UPDATED_AT_HALF_RATE = Decimal("428.21")


async def test_interest_rate_changed_in_the_configuration_applies_to_the_next_answer(
    services: Services, store: SearchStore, set_config: SetConfig
) -> None:
    """Quando a taxa de juros da multa é alterada na configuração, a resposta seguinte já usa a
    nova taxa."""

    # Arrange
    _, protocol_id = await store.add_completed_search()
    view = await services.follow_search.execute(str(protocol_id))
    before = services.presenter.to_internal(view).debts[1].updated_amount
    await set_config(MULTA_RATE_PER_DAY, HALF_MULTA_RATE)

    # Act
    after = services.presenter.to_internal(view).debts[1].updated_amount

    # Assert
    assert (before, after) == (Decimal("555.93"), MULTA_UPDATED_AT_HALF_RATE)


async def test_outbox_publisher_is_wired_to_the_broker_of_the_service(
    services: Services, broker: InMemoryMessageBus, no_wait: None
) -> None:
    """O pedido de busca gravado pela consulta sai para o broker do serviço quando o publicador
    roda."""

    # Arrange
    await services.start_search.execute("ABC1234")

    # Act
    result = await services.outbox_publisher.publish_pending()

    # Assert
    assert result.handled == 1
    assert [message.exchange for message in broker.published] == ["debts.search.requested"]


async def test_consumer_is_wired_to_the_search_completed_queue_and_the_log_publisher(
    services: Services,
    store: SearchStore,
    broker: InMemoryMessageBus,
    logs: pytest.LogCaptureFixture,
) -> None:
    """O consumidor ligado ao broker conclui a busca e deixa o registro da mudança de situação."""

    # Arrange
    await services.consumer.start(broker)
    search_id = await store.add_search()

    # Act
    await broker.publish(DEBTS_SEARCH_COMPLETED, completed_envelope(completed_data(search_id)))

    # Assert
    assert (await store.get_search(search_id)).status == SearchStatus.CONCLUIDA
    assert len(records_named(logs, "status_changed")) == 1


def test_outbox_is_checked_several_times_per_second() -> None:
    """O pedido de busca sai do banco em frações de segundo, enquanto o cliente ainda espera."""

    # Assert
    assert 0 < OUTBOX_POLL_INTERVAL_SECONDS <= 0.5
