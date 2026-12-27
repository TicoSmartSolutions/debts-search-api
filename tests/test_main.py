"""Tests of the service lifecycle: startup order, shared state and shutdown."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import pytest_asyncio
from app import main
from app.cache import NullSearchCache, RedisSearchCache
from app.config import CACHE_TTL_SECONDS, SERVICE_NAME
from app.main import REDIS_TIMEOUT_SECONDS, create_app, lifespan
from fakeredis import FakeAsyncRedis
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine
from vehicle_debts_common.clock import InvalidReferenceDateError
from vehicle_debts_common.contracts.events import DEBTS_SEARCH_COMPLETED
from vehicle_debts_common.messaging.memory import InMemoryMessageBus

from tests.factories import (
    PLATE,
    REFERENCE_DATE,
    acceptance_debts,
    completed_data,
    completed_envelope,
)
from tests.helpers import records_named
from tests.store import SearchStore

REDIS_URL = "redis://cache:6379/0"
WAIT_STEP_SECONDS = 0.02
WAIT_LIMIT_SECONDS = 5.0


class TrackedRedis(FakeAsyncRedis):
    """In-memory Redis that remembers it was closed."""

    closed = False

    async def aclose(self, *args: Any, **kwargs: Any) -> None:
        """Closes the client and records it."""

        self.closed = True
        await super().aclose(*args, **kwargs)


class RedisFactory:
    """Stands in for the ``Redis`` class: records the arguments and returns an in-memory
    client."""

    def __init__(self) -> None:
        """Creates the factory with nothing built yet."""

        self.urls: list[str] = []
        self.kwargs: dict[str, Any] = {}
        self.client = TrackedRedis(decode_responses=True)

    def from_url(self, url: str, **kwargs: Any) -> TrackedRedis:
        """Records the call and returns the client."""

        self.urls.append(url)
        self.kwargs = kwargs

        return self.client


@pytest.fixture
def redis_factory(monkeypatch: pytest.MonkeyPatch) -> RedisFactory:
    """Replaces the Redis class used by the startup."""

    factory = RedisFactory()
    monkeypatch.setattr(main, "Redis", factory)

    return factory


@pytest.fixture
def logging_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replaces the logging setup (it would reset the root logger) and records the service
    name."""

    calls: list[str] = []
    monkeypatch.setattr(main, "configure_logging", calls.append)

    return calls


@pytest.fixture
def startup_env(
    monkeypatch: pytest.MonkeyPatch,
    engine: AsyncEngine,
    broker: InMemoryMessageBus,
    logging_calls: list[str],
) -> None:
    """Environment of a service on the test database and the in-memory broker, without Redis."""

    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///unused.db")
    monkeypatch.setenv("REFERENCE_DATE", REFERENCE_DATE.isoformat())
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(main, "create_database_engine", lambda _url: engine)
    monkeypatch.setattr(main, "build_message_broker", lambda: broker)


@pytest.fixture
def with_redis(monkeypatch: pytest.MonkeyPatch, redis_factory: RedisFactory) -> RedisFactory:
    """Environment that configures Redis."""

    monkeypatch.setenv("REDIS_URL", REDIS_URL)

    return redis_factory


@pytest_asyncio.fixture
async def running_app(startup_env: None) -> AsyncIterator[FastAPI]:
    """The app inside its lifespan (resources ready on ``app.state``)."""

    application = create_app()
    async with lifespan(application):
        yield application


async def wait_until(condition: Callable[[], bool]) -> None:
    """Waits until ``condition`` is true."""

    deadline = asyncio.get_running_loop().time() + WAIT_LIMIT_SECONDS
    while not condition():
        assert asyncio.get_running_loop().time() < deadline, "Condition not met in time."
        await asyncio.sleep(WAIT_STEP_SECONDS)


def test_app_exposes_the_health_and_the_query_routes() -> None:
    """O serviço expõe a verificação de saúde, as consultas públicas e a rota interna."""

    # Act
    paths = set(create_app().openapi()["paths"])

    # Assert
    assert {
        "/health",
        "/api/v1/consultas",
        "/api/v1/consultas/{protocolo}",
        "/internal/v1/consultas/{protocolo}",
    } <= paths


async def test_startup_prepares_the_shared_state(
    running_app: FastAPI, logging_calls: list[str]
) -> None:
    """Ao subir, o serviço prepara o relógio, a configuração, o cache vazio e os casos de uso."""

    # Assert
    state = running_app.state
    assert logging_calls == [SERVICE_NAME]
    assert state.clock.today() == REFERENCE_DATE
    assert state.config.get(CACHE_TTL_SECONDS) == 1500
    assert isinstance(state.cache, NullSearchCache)
    assert all(
        hasattr(state, name)
        for name in ("start_search", "follow_search", "deliver_search", "presenter", "engine")
    )


async def test_startup_without_redis_warns_and_disables_the_cache(
    startup_env: None, logs: pytest.LogCaptureFixture
) -> None:
    """Sem endereço do Redis, o serviço sobe com o cache desligado, deixa um aviso e registra o
    início."""

    # Arrange
    application = create_app()

    # Act
    async with lifespan(application):
        cache = application.state.cache

    # Assert
    assert isinstance(cache, NullSearchCache)
    assert any("REDIS_URL is not set" in record.message for record in logs.records)
    assert len(records_named(logs, "Service started.")) == 1


async def test_startup_with_redis_uses_short_timeouts_and_closes_it_on_shutdown(
    startup_env: None, with_redis: RedisFactory
) -> None:
    """Com Redis configurado, o cache usa esperas curtas e a conexão é fechada ao desligar."""

    # Arrange
    application = create_app()

    # Act
    async with lifespan(application):
        cache = application.state.cache
        closed_while_running = with_redis.client.closed

    # Assert
    assert isinstance(cache, RedisSearchCache)
    assert with_redis.urls == [REDIS_URL]
    assert with_redis.kwargs == {
        "socket_timeout": REDIS_TIMEOUT_SECONDS,
        "socket_connect_timeout": REDIS_TIMEOUT_SECONDS,
        "decode_responses": True,
    }
    assert REDIS_TIMEOUT_SECONDS <= 0.5
    assert closed_while_running is False
    assert with_redis.client.closed is True


async def test_shutdown_closes_the_broker_and_logs_the_stop(
    startup_env: None, broker: InMemoryMessageBus, logs: pytest.LogCaptureFixture
) -> None:
    """Ao desligar, o serviço fecha o broker, espera as tarefas de fundo e registra a parada."""

    # Arrange
    application = create_app()

    # Act
    async with lifespan(application):
        pass

    # Assert
    with pytest.raises(RuntimeError, match="closed"):
        await broker.connect()
    assert len(records_named(logs, "Service stopped.")) == 1


async def test_failure_during_startup_still_releases_everything(
    startup_env: None,
    with_redis: RedisFactory,
    broker: InMemoryMessageBus,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se algo falha ao subir, o serviço ainda fecha o Redis e o broker antes de encerrar."""

    # Arrange
    async def database_down(*_args: Any, **_kwargs: Any) -> None:
        raise ConnectionError("database down")

    monkeypatch.setattr(main, "initialize_database", database_down)

    # Act
    with pytest.raises(ConnectionError, match="database down"):
        async with lifespan(create_app()):
            pytest.fail("The service must not start.")

    # Assert
    assert with_redis.client.closed is True
    with pytest.raises(RuntimeError, match="closed"):
        await broker.connect()
    assert len(records_named(logs, "Service stopped.")) == 1


async def test_failure_during_startup_without_redis_still_stops_cleanly(
    startup_env: None, monkeypatch: pytest.MonkeyPatch, logs: pytest.LogCaptureFixture
) -> None:
    """Se algo falha ao subir sem Redis, o serviço encerra sem erros extras."""

    # Arrange
    async def database_down(*_args: Any, **_kwargs: Any) -> None:
        raise ConnectionError("database down")

    monkeypatch.setattr(main, "initialize_database", database_down)

    # Act / Assert
    with pytest.raises(ConnectionError, match="database down"):
        async with lifespan(create_app()):
            pytest.fail("The service must not start.")

    assert len(records_named(logs, "Service stopped.")) == 1


async def test_invalid_reference_date_stops_the_startup(
    startup_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uma data de referência inválida impede o serviço de subir."""

    # Arrange
    monkeypatch.setenv("REFERENCE_DATE", "10/05/2024")

    # Act / Assert
    with pytest.raises(InvalidReferenceDateError):
        async with lifespan(create_app()):
            pytest.fail("The service must not start.")


async def test_missing_database_address_stops_the_startup(
    startup_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem o endereço do banco de dados, o serviço não sobe."""

    # Arrange
    monkeypatch.delenv("DATABASE_URL")

    # Act / Assert
    with pytest.raises(ValueError, match="DATABASE_URL"):
        async with lifespan(create_app()):
            pytest.fail("The service must not start.")


async def test_query_runs_end_to_end_from_the_request_to_the_cached_answer(
    startup_env: None, with_redis: RedisFactory
) -> None:
    """Consulta completa: 202 com o protocolo e pedido publicado, resposta dos provedores recebida,
    200 ao acompanhar o protocolo e resposta seguinte pelo cache."""

    # Arrange
    application = create_app()
    async with lifespan(application):
        broker: InMemoryMessageBus = application.state.broker
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            accepted = await client.post("/api/v1/consultas", json={"placa": PLATE})
            await wait_until(lambda: len(broker.published) >= 1)
            requested = broker.published[0].envelope

            # Act
            search_id = requested.data["search_id"]
            await broker.publish(
                DEBTS_SEARCH_COMPLETED, completed_envelope(completed_data(search_id))
            )
            first = await client.get(f"/api/v1/consultas/{accepted.json()['protocolo']}")
            second = await client.post("/api/v1/consultas", json={"placa": PLATE})

    # Assert
    assert accepted.status_code == 202
    assert first.status_code == second.status_code == 200
    assert first.json()["debitos"] == second.json()["debitos"]
    assert len(first.json()["debitos"]) == len(acceptance_debts())
    assert first.json()["protocolo"] == accepted.json()["protocolo"]
    assert first.json()["protocolo"] != second.json()["protocolo"]
    assert [m.exchange for m in broker.published].count("debts.search.requested") == 1


async def test_service_notifies_a_result_nobody_received_while_it_runs(
    startup_env: None, store: SearchStore, logs: pytest.LogCaptureFixture
) -> None:
    """Com o serviço no ar, o resultado que ninguém recebeu é avisado em segundo plano, sem
    depender de nenhuma chamada."""

    # Arrange
    _, protocol_id = await store.add_completed_search()
    application = create_app()

    # Act
    async with lifespan(application):
        await wait_until(lambda: len(records_named(logs, "search_notification")) >= 1)

    # Assert
    (record,) = records_named(logs, "search_notification")
    assert record.protocol_id == str(protocol_id)  # type: ignore[attr-defined]
