"""Tests of the long polling that waits for the result of a search."""

import asyncio
from datetime import timedelta
from time import monotonic
from uuid import UUID, uuid4

import pytest
from app.config import LONG_POLL_SECONDS
from app.repository import SearchRepository
from app.services.long_poll import POLL_INTERVAL_SECONDS, LongPoller
from app.services.search_view import SearchReader
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.db import SessionFactory, session_scope

from tests.conftest import SetConfig
from tests.factories import NOW, PROVIDER_RESPONDED_AT, acceptance_debts
from tests.store import SearchStore

FAST_INTERVAL_SECONDS = 0.02
RESULT_DELAY_SECONDS = 0.15
ONE_SECOND = 1
GENEROUS_LIMIT_SECONDS = 0.5


async def finish_later(
    session_factory: SessionFactory, search_id: UUID, delay_seconds: float
) -> None:
    """Completes the search after a delay, like the result event arriving."""

    await asyncio.sleep(delay_seconds)
    async with session_scope(session_factory) as session:
        await SearchRepository(session).finish_search(
            search_id,
            SearchStatus.CONCLUIDA,
            NOW + timedelta(seconds=1),
            provider_responded_at=PROVIDER_RESPONDED_AT,
            debts=acceptance_debts(),
        )


@pytest.mark.parametrize("interval", [0, -1])
def test_poller_refuses_a_pause_that_is_not_positive(
    reader: SearchReader, config: ConfigProxy, interval: float
) -> None:
    """O intervalo entre as consultas ao banco precisa ser maior que zero."""

    # Act / Assert
    with pytest.raises(ValueError, match="must be positive"):
        LongPoller(reader, config, interval)


def test_default_pause_between_reads_is_short() -> None:
    """Por padrão, o resultado é conferido várias vezes por segundo."""

    # Assert
    assert 0 < POLL_INTERVAL_SECONDS <= ONE_SECOND / 2


async def test_unknown_protocol_ends_the_wait_without_view(
    reader: SearchReader, config: ConfigProxy
) -> None:
    """Esperar por um protocolo que não existe termina na hora, sem consulta."""

    # Arrange
    poller = LongPoller(reader, config)

    # Act
    view = await poller.wait(uuid4())

    # Assert
    assert view is None


@pytest.mark.parametrize("final_status", [SearchStatus.CONCLUIDA, SearchStatus.ERRO])
async def test_finished_search_is_answered_without_waiting(
    reader: SearchReader, config: ConfigProxy, store: SearchStore, final_status: SearchStatus
) -> None:
    """Se a busca já terminou, o cliente recebe a resposta na hora, sem esperar."""

    # Arrange
    search_id = await store.add_search(status=final_status)
    protocol_id = await store.add_protocol(search_id)
    poller = LongPoller(reader, config)
    started = monotonic()

    # Act
    view = await poller.wait(protocol_id)

    # Assert
    assert view is not None
    assert view.status == final_status
    assert monotonic() - started < GENEROUS_LIMIT_SECONDS


async def test_pending_search_is_returned_at_once_when_the_wait_is_zero(
    reader: SearchReader, config: ConfigProxy, store: SearchStore, set_config: SetConfig
) -> None:
    """Com a espera configurada em zero, a busca em andamento é devolvida sem aguardar."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, 0)
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)
    poller = LongPoller(reader, config)
    started = monotonic()

    # Act
    view = await poller.wait(protocol_id)

    # Assert
    assert view is not None
    assert view.status == SearchStatus.PENDENTE
    assert monotonic() - started < GENEROUS_LIMIT_SECONDS


async def test_result_that_arrives_during_the_wait_is_returned(
    reader: SearchReader,
    config: ConfigProxy,
    store: SearchStore,
    session_factory: SessionFactory,
    set_config: SetConfig,
) -> None:
    """Se o resultado chega enquanto o cliente espera, ele já recebe a consulta concluída."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, 5)
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)
    poller = LongPoller(reader, config, FAST_INTERVAL_SECONDS)
    finisher = asyncio.create_task(finish_later(session_factory, search_id, RESULT_DELAY_SECONDS))
    started = monotonic()

    # Act
    view = await poller.wait(protocol_id)
    await finisher

    # Assert
    assert view is not None
    assert view.status == SearchStatus.CONCLUIDA
    assert view.debts == tuple(acceptance_debts())
    assert monotonic() - started < ONE_SECOND * 4


async def test_pending_search_is_returned_when_the_wait_runs_out(
    reader: SearchReader, config: ConfigProxy, store: SearchStore, set_config: SetConfig
) -> None:
    """Se o resultado não chega a tempo, o cliente recebe a consulta ainda em andamento."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, ONE_SECOND)
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)
    poller = LongPoller(reader, config, 0.4)
    started = monotonic()

    # Act
    view = await poller.wait(protocol_id)

    # Assert
    assert view is not None
    assert view.status == SearchStatus.PENDENTE
    assert ONE_SECOND * 0.9 <= monotonic() - started < ONE_SECOND * 3
