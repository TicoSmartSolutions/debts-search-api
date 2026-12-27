"""Tests of the use case that delivers a search to the internal consumers."""

from uuid import uuid4

import pytest
from app.container import Services
from app.errors import ProtocolNotFoundError
from vehicle_debts_common.contracts.enums import SearchStatus

from tests.factories import OTHER_PLATE, PLATE, PROVIDER_RESPONDED_AT, acceptance_debts
from tests.store import SearchStore


async def test_completed_search_is_delivered_with_debts_and_answer_time(
    services: Services, store: SearchStore
) -> None:
    """A consulta concluída é entregue ao sistema de pagamentos com os débitos e a hora da
    resposta."""

    # Arrange
    _, protocol_id = await store.add_completed_search()

    # Act
    view = await services.deliver_search.execute(str(protocol_id))

    # Assert
    assert (view.protocol_id, view.plate, view.status) == (
        protocol_id,
        PLATE,
        SearchStatus.CONCLUIDA,
    )
    assert view.provider_responded_at == PROVIDER_RESPONDED_AT
    assert view.debts == tuple(acceptance_debts())


async def test_clean_plate_is_delivered_with_the_answer_time_and_no_debts(
    services: Services, store: SearchStore
) -> None:
    """Uma placa sem débitos também é entregue com a hora da resposta, para valer o prazo do
    pedido."""

    # Arrange
    _, protocol_id = await store.add_completed_search(OTHER_PLATE, debts=[])

    # Act
    view = await services.deliver_search.execute(str(protocol_id))

    # Assert
    assert view.debts == ()
    assert view.provider_responded_at == PROVIDER_RESPONDED_AT


@pytest.mark.parametrize("status", [SearchStatus.PENDENTE, SearchStatus.ERRO])
async def test_unfinished_or_failed_search_is_delivered_as_it_is(
    services: Services, store: SearchStore, status: SearchStatus
) -> None:
    """Uma consulta em andamento ou com erro é entregue como está, sem débitos e sem esperar."""

    # Arrange
    search_id = await store.add_search(status=status)
    protocol_id = await store.add_protocol(search_id)

    # Act
    view = await services.deliver_search.execute(str(protocol_id))

    # Assert
    assert (view.status, view.debts, view.provider_responded_at) == (status, (), None)


@pytest.mark.parametrize("raw", [str(uuid4()), "abc"])
async def test_unknown_protocol_is_not_found(services: Services, raw: str) -> None:
    """Pedir uma consulta que não existe, ou com protocolo inválido, informa que ela não foi
    encontrada."""

    # Act / Assert
    with pytest.raises(ProtocolNotFoundError):
        await services.deliver_search.execute(raw)


async def test_internal_delivery_does_not_count_as_delivery_to_the_user(
    services: Services, store: SearchStore
) -> None:
    """A leitura do sistema de pagamentos não conta como entrega ao usuário."""

    # Arrange
    search_id, protocol_id = await store.add_completed_search()

    # Act
    await services.deliver_search.execute(str(protocol_id))

    # Assert
    assert (await store.get_search(search_id)).delivered_at is None
