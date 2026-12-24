"""Tests of the use case that starts a query for a plate."""

import asyncio
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.cache import CachedSearch, SearchCache
from app.config import LONG_POLL_SECONDS
from app.container import Services
from app.errors import InvalidPlateApiError
from app.models import SearchRecord
from app.repository import SearchRepository
from app.services import start_search as start_search_module
from app.services.expiry import EXPIRED_REASON
from app.services.search_view import SearchView
from app.services.start_search import StartSearchFacade
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_object_session
from vehicle_debts_common.clock import SystemClock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.db import SessionFactory
from vehicle_debts_common.events_bus import DomainEventPublisher
from vehicle_debts_common.messaging.memory import InMemoryMessageBus

from tests.conftest import MutableNow, SetConfig
from tests.factories import (
    NOW,
    OTHER_PLATE,
    PLATE,
    PROVIDER_RESPONDED_AT,
    SEARCH_DEADLINE_SECONDS,
    TOTAL_ORIGINAL,
    acceptance_debts,
)
from tests.helpers import (
    deliver_failure,
    deliver_success,
    records_named,
    wait_for_pending_search,
    wait_for_protocols,
)
from tests.store import SearchStore

REQUESTED_EXCHANGE = "debts.search.requested"
PAST_DEADLINE = NOW.replace(second=SEARCH_DEADLINE_SECONDS + 1)
CACHE_TTL_SECONDS = 600


async def seed_cached_search(
    store: SearchStore, cache: SearchCache, plate: str = PLATE
) -> tuple[UUID, CachedSearch]:
    """Stores a completed search and its cache entry; returns the search id and the entry."""

    search_id, _ = await store.add_completed_search(plate)
    entry = CachedSearch.from_domain(search_id, PROVIDER_RESPONDED_AT, acceptance_debts())
    await cache.put(plate, entry, CACHE_TTL_SECONDS)

    return search_id, entry


@pytest.mark.parametrize("raw_plate", ["ABC12", "1234567", "", "ÀBC1234", "ABC 12345"])
async def test_invalid_plate_is_refused_and_nothing_is_created(
    services: Services, store: SearchStore, raw_plate: str
) -> None:
    """Uma placa com formato inválido é recusada e nenhuma consulta é criada."""

    # Act / Assert
    with pytest.raises(InvalidPlateApiError):
        await services.start_search.execute(raw_plate)

    assert await store.list_protocols() == []
    assert await store.outbox_rows() == []


@pytest.mark.usefixtures("no_wait")
async def test_first_query_of_a_plate_creates_the_protocol_and_requests_the_search(
    services: Services, store: SearchStore
) -> None:
    """A primeira consulta de uma placa cria o protocolo, a busca em andamento e o pedido aos
    provedores."""

    # Act
    view = await services.start_search.execute("abc-1234")

    # Assert
    assert (view.plate, view.status, view.debts) == (PLATE, SearchStatus.PENDENTE, ())
    (search,) = await store.list_searches()
    (protocol,) = await store.list_protocols()
    assert search.status == SearchStatus.PENDENTE
    assert (protocol.id, protocol.search_id, protocol.plate) == (view.protocol_id, search.id, PLATE)
    (outbox,) = await store.outbox_rows()
    assert outbox["exchange"] == REQUESTED_EXCHANGE
    assert outbox["routing_key"] == str(protocol.id)
    assert outbox["published_at"] is None
    assert outbox["envelope"]["data"] == {
        "search_id": str(search.id),
        "protocol_id": str(protocol.id),
        "plate": PLATE,
    }


@pytest.mark.usefixtures("no_wait")
async def test_first_query_is_logged_as_a_new_search_with_the_plate_masked(
    services: Services, logs: pytest.LogCaptureFixture
) -> None:
    """A primeira consulta é registrada como busca nova, sem mostrar a placa inteira."""

    # Act
    await services.start_search.execute(PLATE)

    # Assert
    (record,) = records_named(logs, "search_answered")
    assert record.origin == "NEW_SEARCH"  # type: ignore[attr-defined]
    assert record.cache_used is False  # type: ignore[attr-defined]
    assert PLATE not in logs.text


@pytest.mark.usefixtures("no_wait")
async def test_second_query_of_the_same_plate_reuses_the_search_in_progress(
    services: Services, store: SearchStore, logs: pytest.LogCaptureFixture
) -> None:
    """Uma segunda pessoa consultando a mesma placa recebe outro protocolo, ligado à mesma
    busca."""

    # Arrange
    first = await services.start_search.execute(PLATE)

    # Act
    second = await services.start_search.execute(PLATE)

    # Assert
    assert second.protocol_id != first.protocol_id
    (search,) = await store.list_searches()
    protocols = await store.list_protocols()
    assert {protocol.search_id for protocol in protocols} == {search.id}
    assert len(protocols) == 2
    assert len(await store.outbox_rows()) == 1
    origins = [record.origin for record in records_named(logs, "search_answered")]  # type: ignore[attr-defined]
    assert origins == ["NEW_SEARCH", "REUSED_SEARCH"]


@pytest.mark.usefixtures("no_wait")
async def test_queries_of_different_plates_request_one_search_each(
    services: Services, store: SearchStore
) -> None:
    """Placas diferentes têm buscas diferentes, cada uma com o seu pedido aos provedores."""

    # Act
    await services.start_search.execute(PLATE)
    await services.start_search.execute(OTHER_PLATE)

    # Assert
    assert len(await store.list_searches(PLATE)) == 1
    assert len(await store.list_searches(OTHER_PLATE)) == 1
    assert len(await store.outbox_rows()) == 2


async def test_cached_result_answers_at_once_with_a_new_protocol_and_no_request(
    services: Services,
    store: SearchStore,
    cache: SearchCache,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se a placa foi consultada há pouco, a resposta sai do cache, com protocolo novo e sem pedir
    busca."""

    # Arrange
    search_id, _ = await seed_cached_search(store, cache)
    protocols_before = {protocol.id for protocol in await store.list_protocols()}

    # Act
    view = await services.start_search.execute(PLATE)

    # Assert
    assert view.status == SearchStatus.CONCLUIDA
    assert view.provider_responded_at == PROVIDER_RESPONDED_AT
    assert view.debts == tuple(acceptance_debts())
    assert view.protocol_id not in protocols_before
    new_protocol = next(p for p in await store.list_protocols() if p.id == view.protocol_id)
    assert new_protocol.search_id == search_id
    assert len(await store.list_searches()) == 1
    assert await store.outbox_rows() == []
    (record,) = records_named(logs, "search_answered")
    assert (record.origin, record.cache_used) == ("CACHE", True)  # type: ignore[attr-defined]


@pytest.mark.usefixtures("no_wait")
@pytest.mark.parametrize("case", ["unknown_search", "other_plate", "failed_search"])
async def test_cache_entry_that_does_not_match_the_database_is_ignored(
    services: Services,
    store: SearchStore,
    cache: SearchCache,
    logs: pytest.LogCaptureFixture,
    case: str,
) -> None:
    """Um cache que não bate com o banco é ignorado e a consulta segue como busca nova."""

    # Arrange
    stale_search_id = {
        "unknown_search": uuid4(),
        "other_plate": await store.add_search(OTHER_PLATE, SearchStatus.CONCLUIDA),
        "failed_search": await store.add_search(PLATE, SearchStatus.ERRO),
    }[case]
    stale = CachedSearch.from_domain(stale_search_id, PROVIDER_RESPONDED_AT, acceptance_debts())
    await cache.put(PLATE, stale, CACHE_TTL_SECONDS)

    # Act
    view = await services.start_search.execute(PLATE)

    # Assert
    assert view.status == SearchStatus.PENDENTE
    assert len(await store.outbox_rows()) == 1
    assert len(records_named(logs, "cache_entry_stale")) == 1


@pytest.mark.usefixtures("no_wait")
async def test_query_still_works_when_the_cache_is_out_of_service(
    services: Services, store: SearchStore, fake_redis: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Com o cache fora do ar, a consulta continua funcionando e pede a busca aos provedores."""

    # Arrange
    async def unreachable(*_args: Any, **_kwargs: Any) -> None:
        raise RedisConnectionError("down")

    monkeypatch.setattr(fake_redis, "get", unreachable)

    # Act
    view = await services.start_search.execute(PLATE)

    # Assert
    assert view.status == SearchStatus.PENDENTE
    assert len(await store.outbox_rows()) == 1


async def test_result_that_arrives_during_the_wait_answers_the_same_query(
    services: Services,
    store: SearchStore,
    set_config: SetConfig,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se os provedores respondem enquanto o cliente espera, ele já recebe os débitos na mesma
    chamada."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, 5)
    query = asyncio.create_task(services.start_search.execute(PLATE))
    search_id = await wait_for_pending_search(store)

    # Act
    await deliver_success(services.consumer, search_id)
    view = await query

    # Assert
    assert view.status == SearchStatus.CONCLUIDA
    assert view.debts == tuple(acceptance_debts())
    assert sum(debt.original_amount for debt in view.debts) == TOTAL_ORIGINAL
    assert len(await store.outbox_rows()) == 1
    (record,) = records_named(logs, "search_answered")
    assert record.origin == "NEW_SEARCH"  # type: ignore[attr-defined]


async def test_result_that_arrives_during_the_wait_reaches_everyone_waiting(
    services: Services, store: SearchStore, set_config: SetConfig
) -> None:
    """Duas pessoas esperando a mesma placa recebem o mesmo resultado, com protocolos
    diferentes."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, 5)
    first_query = asyncio.create_task(services.start_search.execute(PLATE))
    search_id = await wait_for_pending_search(store)
    second_query = asyncio.create_task(services.start_search.execute(PLATE))
    await wait_for_protocols(store, 2)

    # Act
    await deliver_success(services.consumer, search_id)
    first, second = await asyncio.gather(first_query, second_query)

    # Assert
    assert first.status == second.status == SearchStatus.CONCLUIDA
    assert first.debts == second.debts == tuple(acceptance_debts())
    assert first.protocol_id != second.protocol_id
    assert len(await store.outbox_rows()) == 1


async def test_query_without_result_in_time_returns_the_pending_view(
    services: Services, store: SearchStore, set_config: SetConfig
) -> None:
    """Se os provedores demoram além da espera, o cliente recebe a consulta em andamento para
    acompanhar."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, 1)

    # Act
    view = await services.start_search.execute(PLATE)

    # Assert
    assert view.status == SearchStatus.PENDENTE
    (protocol,) = await store.list_protocols()
    assert protocol.id == view.protocol_id


@pytest.mark.usefixtures("no_wait")
async def test_query_after_a_completed_result_is_served_from_the_cache(
    services: Services, store: SearchStore
) -> None:
    """Depois que a busca termina, a próxima consulta da placa é respondida pelo cache, sem nova
    busca."""

    # Arrange
    first = await services.start_search.execute(PLATE)
    (search,) = await store.list_searches()
    await deliver_success(services.consumer, search.id)

    # Act
    second = await services.start_search.execute(PLATE)

    # Assert
    assert second.status == SearchStatus.CONCLUIDA
    assert second.debts == tuple(acceptance_debts())
    assert second.protocol_id != first.protocol_id
    assert len(await store.list_searches()) == 1
    assert len(await store.outbox_rows()) == 1


@pytest.mark.usefixtures("no_wait")
async def test_failed_search_frees_the_plate_for_a_new_one(
    services: Services, store: SearchStore
) -> None:
    """Depois que a busca falha, uma nova consulta da placa abre uma busca nova e pede aos
    provedores de novo."""

    # Arrange
    await services.start_search.execute(PLATE)
    (failed,) = await store.list_searches()
    await deliver_failure(services.consumer, failed.id)

    # Act
    view = await services.start_search.execute(PLATE)

    # Assert
    assert view.status == SearchStatus.PENDENTE
    searches = {search.id: search.status for search in await store.list_searches()}
    assert len(searches) == 2
    assert searches[failed.id] == SearchStatus.ERRO
    assert list(searches.values()).count(SearchStatus.PENDENTE) == 1
    assert len(await store.outbox_rows()) == 2


@pytest.mark.usefixtures("no_wait")
async def test_search_past_the_deadline_is_replaced_by_a_new_one(
    services: Services,
    store: SearchStore,
    now_provider: MutableNow,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Uma busca que passou do prazo é encerrada com erro e a nova consulta abre outra busca."""

    # Arrange
    expired_id = await store.add_search()
    await store.add_protocol(expired_id)
    now_provider.value = PAST_DEADLINE

    # Act
    view = await services.start_search.execute(PLATE)

    # Assert
    assert view.status == SearchStatus.PENDENTE
    expired, replacement = await store.list_searches()
    assert (expired.id, expired.status) == (expired_id, SearchStatus.ERRO)
    assert replacement.status == SearchStatus.PENDENTE
    new_protocol = next(p for p in await store.list_protocols() if p.id == view.protocol_id)
    assert new_protocol.search_id == replacement.id
    assert len(await store.outbox_rows()) == 1
    (change,) = records_named(logs, "status_changed")
    assert change.reason == EXPIRED_REASON  # type: ignore[attr-defined]


@pytest.mark.usefixtures("no_wait")
async def test_query_that_loses_the_race_to_expire_a_search_gets_a_live_one(
    services: Services,
    store: SearchStore,
    now_provider: MutableNow,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se outra consulta encerra a busca vencida primeiro, esta não fica presa a ela e abre uma
    busca viva."""

    # Arrange
    dead_id = await store.add_search()
    now_provider.value = PAST_DEADLINE
    real_expire = start_search_module.expire_if_overdue

    async def rival_expires_first(
        repository: SearchRepository, search: SearchRecord, now: datetime, deadline_seconds: int
    ) -> bool:
        # What a concurrent query that committed first does: the row is ERRO in the database
        # while this transaction still holds the stale PENDENTE copy.
        session = async_object_session(search)
        assert session is not None
        table = SearchRecord.__table__
        await session.execute(
            update(table)
            .where(table.c.id == dead_id)
            .values(status=SearchStatus.ERRO, completed_at=now)
        )

        return await real_expire(repository, search, now, deadline_seconds)

    monkeypatch.setattr(start_search_module, "expire_if_overdue", rival_expires_first)

    # Act
    view = await services.start_search.execute(PLATE)

    # Assert
    assert view.status == SearchStatus.PENDENTE
    dead, live = await store.list_searches()
    assert (dead.id, dead.status) == (dead_id, SearchStatus.ERRO)
    assert live.status == SearchStatus.PENDENTE
    protocol = next(p for p in await store.list_protocols() if p.id == view.protocol_id)
    assert protocol.search_id == live.id
    assert len(await store.outbox_rows()) == 1
    assert records_named(logs, "status_changed") == []


@pytest.mark.usefixtures("no_wait")
async def test_simultaneous_queries_on_an_expired_search_end_up_on_the_same_live_search(
    services: Services, store: SearchStore, now_provider: MutableNow
) -> None:
    """Duas consultas ao mesmo tempo sobre uma busca vencida terminam ligadas a uma mesma busca
    viva."""

    # Arrange
    dead_id = await store.add_search()
    now_provider.value = PAST_DEADLINE

    # Act
    first, second = await asyncio.gather(
        services.start_search.execute(PLATE), services.start_search.execute(PLATE)
    )

    # Assert
    assert first.status == second.status == SearchStatus.PENDENTE
    searches = await store.list_searches()
    pending = [search for search in searches if search.status == SearchStatus.PENDENTE]
    assert len(pending) == 1
    assert next(s for s in searches if s.id == dead_id).status == SearchStatus.ERRO
    protocols = {p.id: p.search_id for p in await store.list_protocols()}
    assert protocols[first.protocol_id] == protocols[second.protocol_id] == pending[0].id
    assert len(await store.outbox_rows()) == 1


async def test_vanished_protocol_after_creation_is_reported_as_an_internal_failure(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    cache: SearchCache,
    services: Services,
) -> None:
    """Se o protocolo recém-criado sumir antes da resposta, o erro interno é informado."""

    # Arrange
    class VanishingPoller:
        async def wait(self, protocol_id: UUID) -> SearchView | None:
            return None

    facade = StartSearchFacade(
        session_factory,
        clock,
        config,
        cache,
        services.start_search._outbox,
        VanishingPoller(),  # type: ignore[arg-type]
        DomainEventPublisher(),
    )

    # Act / Assert
    with pytest.raises(RuntimeError, match="vanished"):
        await facade.execute(PLATE)


async def test_outbox_publisher_delivers_the_request_to_the_message_broker(
    services: Services, store: SearchStore, broker: InMemoryMessageBus, set_config: SetConfig
) -> None:
    """O pedido de busca gravado na consulta é entregue ao broker, para os provedores buscarem."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, 0)
    view = await services.start_search.execute(PLATE)

    # Act
    await services.outbox_publisher.publish_pending()

    # Assert
    (message,) = broker.published
    assert message.exchange == REQUESTED_EXCHANGE
    assert message.routing_key == str(view.protocol_id)
    assert message.envelope.data["plate"] == PLATE
    (outbox,) = await store.outbox_rows()
    assert outbox["published_at"] is not None
