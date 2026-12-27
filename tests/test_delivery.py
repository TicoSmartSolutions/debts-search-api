"""Tests of the recorder that marks a search as delivered."""

from typing import Any
from uuid import uuid4

import pytest
from app.services.delivery import DeliveryRecorder
from sqlalchemy.exc import OperationalError
from vehicle_debts_common.clock import SystemClock
from vehicle_debts_common.db import SessionFactory

from tests.factories import NOW
from tests.helpers import records_named
from tests.store import SearchStore


async def test_delivery_is_recorded_on_the_search_of_the_protocol(
    session_factory: SessionFactory, clock: SystemClock, store: SearchStore
) -> None:
    """A entrega do protocolo fica registrada na busca a que ele pertence."""

    # Arrange
    search_id, protocol_id = await store.add_completed_search()
    recorder = DeliveryRecorder(session_factory, clock)

    # Act
    await recorder.mark_delivered(protocol_id)

    # Assert
    assert (await store.get_search(search_id)).delivered_at == NOW


async def test_delivery_of_an_unknown_protocol_changes_nothing(
    session_factory: SessionFactory, clock: SystemClock, store: SearchStore
) -> None:
    """Um protocolo desconhecido não marca nenhuma busca."""

    # Arrange
    search_id, _ = await store.add_completed_search()
    recorder = DeliveryRecorder(session_factory, clock)

    # Act
    await recorder.mark_delivered(uuid4())

    # Assert
    assert (await store.get_search(search_id)).delivered_at is None


async def test_database_failure_is_logged_and_does_not_break_the_answer(
    clock: SystemClock, logs: pytest.LogCaptureFixture
) -> None:
    """Se o banco falha ao registrar a entrega, o cliente ainda recebe o resultado; só fica o
    aviso."""

    # Arrange
    def broken_session_factory(*_args: Any, **_kwargs: Any) -> Any:
        raise OperationalError("UPDATE", {}, ConnectionError("database down"))

    recorder = DeliveryRecorder(broken_session_factory, clock)  # type: ignore[arg-type]
    protocol_id = uuid4()

    # Act
    await recorder.mark_delivered(protocol_id)

    # Assert
    (record,) = records_named(logs, "delivery_not_recorded")
    assert record.protocol_id == str(protocol_id)  # type: ignore[attr-defined]
