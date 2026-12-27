"""FastAPI entry point: routes, tracing and the service lifecycle (startup/shutdown).

Startup order: logs, settings, business clock (an invalid ``REFERENCE_DATE`` stops the service),
database (schema + tables), configuration defaults and the in-memory configuration refresh, cache,
message broker, then the outbox publisher, the undelivered-result notifier and the
``debts.search.completed`` consumer.
Importing this module opens no connection: everything happens in the lifespan.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Final

from fastapi import FastAPI
from redis.asyncio import Redis
from vehicle_debts_common.clock import build_clock
from vehicle_debts_common.config_proxy import ConfigProxy, ensure_config_defaults
from vehicle_debts_common.db import (
    create_database_engine,
    create_session_factory,
    initialize_database,
)
from vehicle_debts_common.logging import configure_logging
from vehicle_debts_common.messaging.factory import build_message_broker
from vehicle_debts_common.tracing import TraceMiddleware

from app.cache import NullSearchCache, RedisSearchCache, SearchCache
from app.config import CONFIG_KEYS, SERVICE_NAME, Settings
from app.container import build_services
from app.errors import register_error_handlers
from app.models import CONFIG_TABLE, Base
from app.routes import consultas, internal

REDIS_TIMEOUT_SECONDS: Final = 0.5  # An outage must cost milliseconds, not seconds, per query.

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepares the shared resources on ``app.state`` and releases them on shutdown.

    State exposed to routes and background tasks: ``settings``, ``clock``, ``engine``,
    ``session_factory``, ``config`` (in-memory ``ConfigProxy``), ``cache``, ``broker`` and the use
    cases (``start_search``, ``follow_search``, ``deliver_search``, ``presenter``).
    """

    configure_logging(SERVICE_NAME)
    settings = Settings.from_env()
    clock = build_clock()
    engine = create_database_engine(settings.database_url)
    broker = build_message_broker()
    redis_client = _build_redis_client(settings)
    stop_event = asyncio.Event()
    tasks: list[asyncio.Task[None]] = []

    try:
        await initialize_database(engine, Base.metadata)
        session_factory = create_session_factory(engine)
        await ensure_config_defaults(session_factory, CONFIG_TABLE, CONFIG_KEYS, clock)
        config = ConfigProxy(session_factory, CONFIG_TABLE, CONFIG_KEYS)
        await config.refresh()
        tasks.append(asyncio.create_task(config.run(stop_event)))

        cache: SearchCache = RedisSearchCache(redis_client) if redis_client else NullSearchCache()
        await broker.connect()
        services = build_services(
            session_factory=session_factory, clock=clock, config=config, cache=cache, broker=broker
        )
        tasks.append(asyncio.create_task(services.outbox_publisher.run(stop_event)))
        tasks.append(asyncio.create_task(services.undelivered_notifier.run(stop_event)))
        await services.consumer.start(broker)

        app.state.settings = settings
        app.state.clock = clock
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.config = config
        app.state.cache = cache
        app.state.broker = broker
        app.state.start_search = services.start_search
        app.state.follow_search = services.follow_search
        app.state.deliver_search = services.deliver_search
        app.state.presenter = services.presenter
        logger.info("Service started.")

        yield
    finally:
        stop_event.set()
        await broker.close()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task
        if redis_client is not None:
            await redis_client.aclose()
        await engine.dispose()
        logger.info("Service stopped.")


def _build_redis_client(settings: Settings) -> Redis | None:
    """Creates the Redis client (lazy, short timeouts); ``None`` when Redis is not configured."""

    if settings.redis_url is None:
        logger.warning("REDIS_URL is not set: the search cache is disabled.")
        return None

    return Redis.from_url(
        settings.redis_url,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        decode_responses=True,
    )


def create_app() -> FastAPI:
    """Builds the FastAPI application."""

    application = FastAPI(title=SERVICE_NAME, lifespan=lifespan)
    application.add_middleware(TraceMiddleware)
    register_error_handlers(application)
    application.add_api_route("/health", health, methods=["GET"])
    application.include_router(consultas.router)
    application.include_router(internal.router)

    return application


async def health() -> dict[str, str]:
    """Liveness probe used by Docker and the Compose health checks."""

    return {"status": "ok"}


app = create_app()
