"""Helpers shared by the use case tests."""

import asyncio
import logging
from uuid import UUID

import pytest
from app.consumer import SearchCompletedConsumer

from tests.factories import PLATE, completed_data, completed_envelope, failed_data
from tests.store import SearchStore

WAIT_STEP_SECONDS = 0.02
WAIT_LIMIT_SECONDS = 5.0


def records_named(caplog: pytest.LogCaptureFixture, message: str) -> list[logging.LogRecord]:
    """Returns the captured log records whose message is ``message``."""

    return [record for record in caplog.records if record.message == message]


async def deliver_success(consumer: SearchCompletedConsumer, search_id: UUID) -> None:
    """Delivers a successful ``debts.search.completed`` with the acceptance debts."""

    await consumer.handle(completed_envelope(completed_data(search_id)))


async def deliver_failure(consumer: SearchCompletedConsumer, search_id: UUID) -> None:
    """Delivers a ``debts.search.completed`` saying that the providers failed."""

    await consumer.handle(completed_envelope(failed_data(search_id)))


async def wait_for_pending_search(store: SearchStore, plate: str = PLATE) -> UUID:
    """Waits until the search of the plate exists and returns its id."""

    deadline = asyncio.get_running_loop().time() + WAIT_LIMIT_SECONDS
    while asyncio.get_running_loop().time() < deadline:
        searches = await store.list_searches(plate)
        if searches:
            return searches[0].id
        await asyncio.sleep(WAIT_STEP_SECONDS)

    raise AssertionError("The search was not created in time.")


async def wait_for_protocols(store: SearchStore, count: int) -> None:
    """Waits until at least ``count`` protocols exist."""

    deadline = asyncio.get_running_loop().time() + WAIT_LIMIT_SECONDS
    while asyncio.get_running_loop().time() < deadline:
        if len(await store.list_protocols()) >= count:
            return
        await asyncio.sleep(WAIT_STEP_SECONDS)

    raise AssertionError("The protocols were not created in time.")
