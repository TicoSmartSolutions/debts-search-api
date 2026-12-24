"""Tests of the domain events and their log subscribers (Observer)."""

import logging
from uuid import uuid4

import pytest
from app.observers import (
    SEARCH_ENTITY,
    AnswerOrigin,
    SearchAnswered,
    build_event_publisher,
    log_search_answered,
)
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.events_bus import DomainEvent, StatusChanged

from tests.factories import NOW, PLATE

MASKED_PLATE = "ABC***4"


def make_answered(
    origin: AnswerOrigin, fetchers: tuple[str, ...] = ("provider-a",)
) -> SearchAnswered:
    """Builds the event of a protocol answered from ``origin``."""

    return SearchAnswered(
        occurred_at=NOW,
        protocol_id=uuid4(),
        plate=PLATE,
        status=SearchStatus.CONCLUIDA,
        origin=origin,
        debts_count=2,
        fetchers=fetchers,
    )


def search_answered_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """Returns the ``search_answered`` log records."""

    return [record for record in caplog.records if record.message == "search_answered"]


@pytest.mark.parametrize(
    ("origin", "cache_used"),
    [
        (AnswerOrigin.CACHE, True),
        (AnswerOrigin.NEW_SEARCH, False),
        (AnswerOrigin.REUSED_SEARCH, False),
        (AnswerOrigin.FOLLOW_UP, False),
    ],
)
def test_answer_is_logged_with_the_origin_and_whether_the_cache_was_used(
    logs: pytest.LogCaptureFixture, origin: AnswerOrigin, cache_used: bool
) -> None:
    """Cada consulta respondida gera um registro que informa de onde veio a resposta e se usou o
    cache."""

    # Arrange
    event = make_answered(origin)

    # Act
    log_search_answered(event)

    # Assert
    (record,) = search_answered_records(logs)
    assert record.origin == origin.value  # type: ignore[attr-defined]
    assert record.cache_used is cache_used  # type: ignore[attr-defined]
    assert record.status == "CONCLUIDA"  # type: ignore[attr-defined]
    assert record.debts_count == 2  # type: ignore[attr-defined]
    assert record.fetchers == ["provider-a"]  # type: ignore[attr-defined]


def test_answer_log_never_shows_the_whole_plate(logs: pytest.LogCaptureFixture) -> None:
    """O registro da consulta mostra a placa mascarada, nunca inteira."""

    # Arrange
    event = make_answered(AnswerOrigin.NEW_SEARCH)

    # Act
    log_search_answered(event)

    # Assert
    (record,) = search_answered_records(logs)
    assert record.plate == MASKED_PLATE  # type: ignore[attr-defined]
    assert PLATE not in logs.text


def test_log_subscriber_ignores_other_events(logs: pytest.LogCaptureFixture) -> None:
    """Eventos que não são de consulta respondida não geram registro de resposta."""

    # Arrange
    other_event = DomainEvent(occurred_at=NOW)

    # Act
    log_search_answered(other_event)

    # Assert
    assert search_answered_records(logs) == []


def test_publisher_delivers_answers_and_status_changes_to_the_logs(
    logs: pytest.LogCaptureFixture,
) -> None:
    """O publicador já vem com os registros de consulta respondida e de mudança de situação da
    busca."""

    # Arrange
    publisher = build_event_publisher()
    change = StatusChanged(
        occurred_at=NOW,
        entity=SEARCH_ENTITY,
        entity_id="search-1",
        from_status="PENDENTE",
        to_status="CONCLUIDA",
    )

    # Act
    publisher.publish(make_answered(AnswerOrigin.CACHE))
    publisher.publish(change)

    # Assert
    messages = [record.message for record in logs.records]
    assert "search_answered" in messages
    assert "status_changed" in messages
