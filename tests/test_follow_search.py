"""Tests of the use case that follows a query by its protocol."""

from uuid import uuid4

import pytest
from app.container import Services
from app.errors import ProtocolNotFoundError
from app.services.follow_search import parse_protocol_id
from vehicle_debts_common.contracts.enums import SearchStatus

from tests.factories import PLATE, PROVIDER_RESPONDED_AT, acceptance_debts
from tests.helpers import records_named
from tests.store import SearchStore


def test_protocol_in_the_url_is_read_as_an_identifier() -> None:
    """Um protocolo escrito corretamente na URL é entendido como o identificador da consulta."""

    # Arrange
    protocol = uuid4()

    # Act
    parsed = parse_protocol_id(str(protocol))

    # Assert
    assert parsed == protocol


@pytest.mark.parametrize("raw", ["abc", "", "123", "not-a-protocol"])
def test_protocol_that_is_not_an_identifier_is_treated_as_not_found(raw: str) -> None:
    """Um protocolo escrito de forma inválida é tratado como consulta não encontrada."""

    # Act / Assert
    with pytest.raises(ProtocolNotFoundError):
        parse_protocol_id(raw)


async def test_completed_query_is_followed_with_its_debts(
    services: Services, store: SearchStore, logs: pytest.LogCaptureFixture
) -> None:
    """Quem acompanha uma consulta concluída recebe a placa, a hora da resposta e os débitos."""

    # Arrange
    _, protocol_id = await store.add_completed_search()

    # Act
    view = await services.follow_search.execute(str(protocol_id))

    # Assert
    assert (view.protocol_id, view.plate, view.status) == (
        protocol_id,
        PLATE,
        SearchStatus.CONCLUIDA,
    )
    assert view.provider_responded_at == PROVIDER_RESPONDED_AT
    assert view.debts == tuple(acceptance_debts())
    (record,) = records_named(logs, "search_answered")
    assert record.origin == "FOLLOW_UP"  # type: ignore[attr-defined]


async def test_query_in_progress_is_followed_without_waiting(
    services: Services, store: SearchStore
) -> None:
    """Quem acompanha uma consulta ainda em andamento recebe a situação atual, sem esperar."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)

    # Act
    view = await services.follow_search.execute(str(protocol_id))

    # Assert
    assert (view.status, view.debts) == (SearchStatus.PENDENTE, ())


async def test_unknown_protocol_is_not_found(
    services: Services, logs: pytest.LogCaptureFixture
) -> None:
    """Acompanhar um protocolo que não existe informa que a consulta não foi encontrada."""

    # Act / Assert
    with pytest.raises(ProtocolNotFoundError):
        await services.follow_search.execute(str(uuid4()))

    assert records_named(logs, "search_answered") == []


async def test_protocol_with_an_invalid_format_is_not_found(services: Services) -> None:
    """Acompanhar um protocolo com formato inválido informa que a consulta não foi encontrada."""

    # Act / Assert
    with pytest.raises(ProtocolNotFoundError):
        await services.follow_search.execute("abc")
