"""Tests of the use case that applies the result published by the fetchers."""

from uuid import UUID, uuid4

import pytest
from app.cache import KEY_PREFIX, SearchCache
from app.config import CACHE_TTL_SECONDS
from app.models import PROCESSED_EVENTS_TABLE
from app.observers import build_event_publisher
from app.services.complete_search import (
    CompleteSearchFacade,
    InvalidCompletionError,
)
from fakeredis import FakeAsyncRedis
from vehicle_debts_common.clock import SystemClock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchOutcome, SearchStatus
from vehicle_debts_common.contracts.events import DebtsSearchCompletedData
from vehicle_debts_common.db import SessionFactory
from vehicle_debts_common.events_bus import DomainEventPublisher
from vehicle_debts_common.inbox import Inbox

from tests.conftest import SetConfig
from tests.factories import (
    NOW,
    OTHER_PLATE,
    PLATE,
    PROVIDER_RESPONDED_AT,
    acceptance_debts,
    completed_data,
    completed_envelope,
    failed_data,
    make_raw_response,
)
from tests.helpers import records_named
from tests.store import SearchStore

CUSTOM_TTL_SECONDS = 60


@pytest.fixture
def facade(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    cache: SearchCache,
) -> CompleteSearchFacade:
    """Use case on the test database, cache and a publisher that logs."""

    publisher: DomainEventPublisher = build_event_publisher()

    return CompleteSearchFacade(
        session_factory, Inbox(PROCESSED_EVENTS_TABLE, clock), clock, config, cache, publisher
    )


async def apply(facade: CompleteSearchFacade, data: DebtsSearchCompletedData) -> None:
    """Applies the result in a new envelope."""

    await facade.execute(completed_envelope(data), data)


async def test_success_stores_the_debts_without_interest_and_the_raw_responses(
    facade: CompleteSearchFacade, store: SearchStore
) -> None:
    """A resposta dos provedores é gravada com os valores originais, sem juros, e com as respostas
    brutas."""

    # Arrange
    search_id = await store.add_search()
    data = completed_data(search_id, raw_responses=[make_raw_response()])

    # Act
    await apply(facade, data)

    # Assert
    search = await store.get_search(search_id)
    assert search.status == SearchStatus.CONCLUIDA
    assert search.provider_responded_at == PROVIDER_RESPONDED_AT
    assert search.completed_at == NOW
    assert [d.to_domain() for d in await store.list_debts(search_id)] == acceptance_debts()
    assert len(await store.list_raw_responses(search_id)) == 1


async def test_success_puts_the_result_in_the_cache_with_the_configured_lifetime(
    facade: CompleteSearchFacade,
    store: SearchStore,
    cache: SearchCache,
    fake_redis: FakeAsyncRedis,
    set_config: SetConfig,
) -> None:
    """Depois de gravar, o resultado vai para o cache pelo tempo definido na configuração."""

    # Arrange
    await set_config(CACHE_TTL_SECONDS, CUSTOM_TTL_SECONDS)
    search_id = await store.add_search()

    # Act
    await apply(facade, completed_data(search_id))

    # Assert
    cached = await cache.get(PLATE)
    assert cached is not None
    assert cached.search_id == search_id
    assert cached.provider_responded_at == PROVIDER_RESPONDED_AT
    assert cached.to_domain_debts() == acceptance_debts()
    assert 0 < await fake_redis.ttl(f"{KEY_PREFIX}{PLATE}") <= CUSTOM_TTL_SECONDS


async def test_success_announces_the_change_from_pending_to_completed(
    facade: CompleteSearchFacade, store: SearchStore, logs: pytest.LogCaptureFixture
) -> None:
    """A conclusão da busca é registrada como mudança de em andamento para concluída."""

    # Arrange
    search_id = await store.add_search()

    # Act
    await apply(facade, completed_data(search_id))

    # Assert
    (change,) = records_named(logs, "status_changed")
    assert (change.from_status, change.to_status) == ("PENDENTE", "CONCLUIDA")  # type: ignore[attr-defined]
    assert change.entity_id == str(search_id)  # type: ignore[attr-defined]


async def test_plate_without_debts_is_completed_and_cached_with_an_empty_list(
    facade: CompleteSearchFacade, store: SearchStore, cache: SearchCache
) -> None:
    """Uma placa sem débitos termina como concluída, com a hora da resposta e lista vazia no
    cache."""

    # Arrange
    search_id = await store.add_search(OTHER_PLATE)

    # Act
    await apply(facade, completed_data(search_id, debts=[], plate=OTHER_PLATE))

    # Assert
    search = await store.get_search(search_id)
    assert (search.status, search.provider_responded_at) == (
        SearchStatus.CONCLUIDA,
        PROVIDER_RESPONDED_AT,
    )
    assert await store.list_debts(search_id) == []
    cached = await cache.get(OTHER_PLATE)
    assert cached is not None
    assert cached.to_domain_debts() == []


async def test_failure_ends_the_search_with_error_and_caches_nothing(
    facade: CompleteSearchFacade,
    store: SearchStore,
    cache: SearchCache,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se os provedores não conseguiram responder, a busca termina com erro, sem débitos e sem
    cache."""

    # Arrange
    search_id = await store.add_search()

    # Act
    await apply(facade, failed_data(search_id))

    # Assert
    search = await store.get_search(search_id)
    assert (search.status, search.provider_responded_at) == (SearchStatus.ERRO, None)
    assert await store.list_debts(search_id) == []
    assert await cache.get(PLATE) is None
    (change,) = records_named(logs, "status_changed")
    assert (change.to_status, change.reason) == ("ERRO", "PROVIDERS_FAILED")  # type: ignore[attr-defined]


async def test_repeated_message_does_not_duplicate_the_effects(
    facade: CompleteSearchFacade, store: SearchStore, logs: pytest.LogCaptureFixture
) -> None:
    """Se a mesma mensagem chega duas vezes, os débitos não são duplicados e o repetido é só
    registrado."""

    # Arrange
    search_id = await store.add_search()
    data = completed_data(search_id, raw_responses=[make_raw_response()])
    envelope = completed_envelope(data)

    # Act
    await facade.execute(envelope, data)
    await facade.execute(envelope, data)

    # Assert
    assert len(await store.list_debts(search_id)) == len(acceptance_debts())
    assert len(await store.list_raw_responses(search_id)) == 1
    assert await store.processed_event_count() == 1
    assert len(records_named(logs, "status_changed")) == 1
    assert len(records_named(logs, "search_event_already_processed")) == 1


@pytest.mark.parametrize("final_status", [SearchStatus.ERRO, SearchStatus.CONCLUIDA])
async def test_late_result_for_a_finished_search_is_ignored(
    facade: CompleteSearchFacade,
    store: SearchStore,
    cache: SearchCache,
    logs: pytest.LogCaptureFixture,
    final_status: SearchStatus,
) -> None:
    """Um resultado que chega depois de a busca já ter terminado é ignorado: nada é gravado nem
    guardado no cache."""

    # Arrange
    search_id = await store.add_search(status=final_status)

    # Act
    await apply(facade, completed_data(search_id))

    # Assert
    assert (await store.get_search(search_id)).status == final_status
    assert await store.list_debts(search_id) == []
    assert await cache.get(PLATE) is None
    assert records_named(logs, "status_changed") == []


async def test_result_for_an_unknown_search_is_dropped_with_a_warning(
    facade: CompleteSearchFacade,
    store: SearchStore,
    cache: SearchCache,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Um resultado de uma busca que não existe é descartado e só deixa um aviso no registro."""

    # Arrange
    data = completed_data(uuid4())

    # Act
    await apply(facade, data)

    # Assert
    assert await store.list_searches() == []
    assert await cache.get(PLATE) is None
    (warning,) = records_named(logs, "search_result_for_unknown_search")
    assert warning.search_id == data.search_id  # type: ignore[attr-defined]


async def test_result_with_an_identifier_that_is_not_valid_is_dropped_with_a_warning(
    facade: CompleteSearchFacade, store: SearchStore, logs: pytest.LogCaptureFixture
) -> None:
    """Um resultado com identificador de busca inválido é descartado e só deixa um aviso no
    registro."""

    # Arrange
    search_id = await store.add_search()
    data = completed_data("not-a-uuid")

    # Act
    await apply(facade, data)

    # Assert
    assert (await store.get_search(search_id)).status == SearchStatus.PENDENTE
    assert len(records_named(logs, "search_result_with_invalid_id")) == 1


async def test_success_without_the_provider_answer_time_is_rejected_and_changes_nothing(
    facade: CompleteSearchFacade, store: SearchStore
) -> None:
    """Um sucesso que não informa quando o provedor respondeu é rejeitado e a busca continua em
    andamento."""

    # Arrange
    search_id = await store.add_search()
    data = completed_data(search_id, status=SearchOutcome.SUCCESS, provider_responded_at=None)

    # Act / Assert
    with pytest.raises(InvalidCompletionError, match="provider_responded_at"):
        await apply(facade, data)

    assert (await store.get_search(search_id)).status == SearchStatus.PENDENTE
    assert await store.processed_event_count() == 0


async def test_result_of_the_search_is_applied_to_the_matching_search_only(
    facade: CompleteSearchFacade, store: SearchStore
) -> None:
    """O resultado de uma placa só termina a busca daquela placa, e a busca de outra placa segue em
    andamento."""

    # Arrange
    target: UUID = await store.add_search(PLATE)
    other: UUID = await store.add_search(OTHER_PLATE)

    # Act
    await apply(facade, completed_data(target))

    # Assert
    assert (await store.get_search(target)).status == SearchStatus.CONCLUIDA
    assert (await store.get_search(other)).status == SearchStatus.PENDENTE
