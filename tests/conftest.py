"""Fixtures shared by the tests.

The database is a real SQL engine (SQLite through ``aiosqlite``, one file per test, with the
``search`` schema attached), Redis is ``fakeredis`` and the broker is the in-memory bus of the
shared library. Nothing here opens a network connection.
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from app.cache import RedisSearchCache, SearchCache
from app.config import CONFIG_KEYS, LONG_POLL_SECONDS
from app.container import Services, build_services
from app.main import create_app
from app.models import CONFIG_TABLE, Base
from app.services.search_view import SearchReader
from fakeredis import FakeAsyncRedis
from fastapi import FastAPI
from sqlalchemy import DateTime, delete, event, insert
from sqlalchemy.engine import Dialect
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.types import TypeDecorator
from vehicle_debts_common.clock import SystemClock
from vehicle_debts_common.config_proxy import ConfigKey, ConfigProxy
from vehicle_debts_common.db import (
    SessionFactory,
    create_schema_and_tables,
    create_session_factory,
    session_scope,
)
from vehicle_debts_common.events_bus import DomainEvent, DomainEventPublisher, StatusChanged
from vehicle_debts_common.messaging.memory import InMemoryMessageBus

from tests.factories import NOW, REFERENCE_DATE
from tests.store import SearchStore

SEARCH_SCHEMA = "search"

SetConfig = Callable[[ConfigKey[Any], Any], Awaitable[None]]


class UtcDateTime(TypeDecorator[datetime]):
    """Timezone-aware datetime for SQLite, which drops the offset PostgreSQL keeps.

    The production columns are ``DateTime(timezone=True)``; SQLite returns them naive, so the
    tests give the same columns a type that restores UTC and the code under test sees what it
    would see on PostgreSQL.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Stores the instant in UTC."""

        return value.astimezone(UTC) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Reads the stored instant back as UTC."""

        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)

        return value


@pytest.fixture(scope="session", autouse=True)
def _timezone_aware_columns() -> None:
    """Gives every datetime column of the metadata the SQLite-safe UTC type (once per run)."""

    for table in Base.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, DateTime):
                column.type = UtcDateTime(timezone=True)


class MutableNow:
    """Source of the real instant that a test can move forward."""

    def __init__(self, value: datetime) -> None:
        """Starts at ``value``."""

        self.value = value

    def __call__(self) -> datetime:
        """Returns the current instant."""

        return self.value


@pytest.fixture
def now_provider() -> MutableNow:
    """The real instant of the test (``NOW``), movable by the test."""

    return MutableNow(NOW)


@pytest.fixture
def reference_date() -> date:
    """Business date of the calculations."""

    return REFERENCE_DATE


@pytest.fixture
def clock(now_provider: MutableNow, reference_date: date) -> SystemClock:
    """Clock with the fixed business date 2024-05-10 and a movable real instant."""

    return SystemClock(reference_date=reference_date, now_provider=now_provider)


def _attach_search_schema(engine: AsyncEngine, database_file: Path) -> None:
    """Attaches the ``search`` schema (a second SQLite file) to every new connection."""

    @event.listens_for(engine.sync_engine, "connect")
    def attach(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute(f"ATTACH DATABASE ? AS {SEARCH_SCHEMA}", (str(database_file),))
        cursor.close()


@pytest_asyncio.fixture
async def engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    """SQL engine with the whole schema created, like the service does on startup."""

    database = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'main.db'}")
    _attach_search_schema(database, tmp_path / "search.db")
    await create_schema_and_tables(database, Base.metadata)

    yield database

    await database.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> SessionFactory:
    """Session factory of the test database."""

    return create_session_factory(engine)


@pytest.fixture
def store(session_factory: SessionFactory) -> SearchStore:
    """Direct access to the rows (seed and read)."""

    return SearchStore(session_factory)


@pytest_asyncio.fixture
async def config(session_factory: SessionFactory) -> ConfigProxy:
    """In-memory configuration that starts with the code defaults."""

    proxy = ConfigProxy(session_factory, CONFIG_TABLE, CONFIG_KEYS)
    await proxy.refresh()

    return proxy


@pytest.fixture
def set_config(session_factory: SessionFactory, config: ConfigProxy) -> SetConfig:
    """Writes a configuration value to the database table and reloads the in-memory copy."""

    async def apply(key: ConfigKey[Any], value: Any) -> None:
        async with session_scope(session_factory) as session:
            await session.execute(delete(CONFIG_TABLE).where(CONFIG_TABLE.c.key == key.name))
            await session.execute(
                insert(CONFIG_TABLE).values(key=key.name, value=key.dump(value), updated_at=NOW)
            )

        await config.refresh()

    return apply


@pytest_asyncio.fixture
async def no_wait(set_config: SetConfig) -> None:
    """Long polling disabled: a search that is still pending is answered at once."""

    await set_config(LONG_POLL_SECONDS, 0)


@pytest_asyncio.fixture
async def fake_redis() -> AsyncIterator[FakeAsyncRedis]:
    """In-memory Redis."""

    client = FakeAsyncRedis(decode_responses=True)

    yield client

    await client.aclose()


@pytest.fixture
def cache(fake_redis: FakeAsyncRedis) -> SearchCache:
    """Search cache on the in-memory Redis."""

    return RedisSearchCache(fake_redis)


@pytest.fixture
def broker() -> InMemoryMessageBus:
    """In-memory message broker."""

    return InMemoryMessageBus()


@pytest.fixture
def services(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    cache: SearchCache,
    broker: InMemoryMessageBus,
) -> Services:
    """The use cases wired as in production, on the test doubles."""

    return build_services(
        session_factory=session_factory, clock=clock, config=config, cache=cache, broker=broker
    )


@pytest.fixture
def events() -> list[DomainEvent]:
    """Status changes published by the ``reader``."""

    return []


@pytest.fixture
def reader(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    events: list[DomainEvent],
) -> SearchReader:
    """Reader of searches that records the status changes it publishes."""

    publisher = DomainEventPublisher()
    publisher.subscribe(StatusChanged, events.append)

    return SearchReader(session_factory, clock, config, publisher)


@pytest.fixture
def application(services: Services) -> FastAPI:
    """The FastAPI app with the use cases on ``app.state`` (what the lifespan does)."""

    created = create_app()
    created.state.start_search = services.start_search
    created.state.follow_search = services.follow_search
    created.state.deliver_search = services.deliver_search
    created.state.presenter = services.presenter

    return created


@pytest_asyncio.fixture
async def api_client(application: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client that talks to the app in process."""

    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def logs(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    """Captures the logs from INFO up."""

    caplog.set_level(logging.INFO)

    return caplog


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    """Puts the root logger back as it was (the lifespan reconfigures it)."""

    root = logging.getLogger()
    handlers = list(root.handlers)
    level = root.level

    yield

    root.handlers[:] = handlers
    root.setLevel(level)
