"""Tests of the journey trace: one ``trace_id`` per protocol, stored at its creation (FEAT-002).

The ``trace_id`` of the request that created a protocol is the journey of that protocol. Reads,
reused searches, the search result, the deadline expiry and the notification join it, so every
log line of the journey carries both the ``trace_id`` and the ``protocol_id``.
"""

import json
import logging
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from app.cache import CachedSearch, SearchCache
from app.container import Services
from app.services.journey import Journey, journey_scope
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.logging import JsonFormatter
from vehicle_debts_common.tracing import (
    PROTOCOL_ID_HEADER,
    TRACE_ID_HEADER,
    current_trace_context,
    new_trace_context,
    use_trace_context,
)

from tests.conftest import MutableNow
from tests.factories import (
    NOW,
    PLATE,
    PROVIDER_RESPONDED_AT,
    SEARCH_DEADLINE_SECONDS,
    acceptance_debts,
    completed_data,
    completed_envelope,
)
from tests.helpers import records_named
from tests.store import SearchStore

CONSULTAS = "/api/v1/consultas"
INTERNAL = "/internal/v1/consultas"
JOURNEY_TRACE_ID = "1" * 32
CACHE_TTL_SECONDS = 1500
LATER = NOW + timedelta(seconds=SEARCH_DEADLINE_SECONDS + 1)


@pytest.fixture
def json_logs(logs: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    """Captured logs rendered as the services write them (JSON with the bound trace fields)."""

    logs.handler.setFormatter(JsonFormatter())

    return logs


def json_entries(logs: pytest.LogCaptureFixture, message: str) -> list[dict[str, Any]]:
    """Returns the JSON log lines whose message is ``message``."""

    lines = (json.loads(line) for line in logs.text.splitlines() if line.startswith("{"))

    return [line for line in lines if line["message"] == message]


async def seed_pending_search(store: SearchStore) -> tuple[UUID, UUID]:
    """Stores a pending search whose first protocol has the journey trace; returns both ids."""

    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id, trace_id=JOURNEY_TRACE_ID)

    return search_id, protocol_id


async def test_reading_a_protocol_answers_with_the_trace_stored_at_its_creation(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Ler um protocolo, pela rota pública ou pela interna, responde com o código de rastreamento
    gravado quando ele foi criado, e com o próprio protocolo."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id, trace_id=JOURNEY_TRACE_ID)

    # Act
    public = await api_client.get(f"{CONSULTAS}/{protocol_id}")
    internal = await api_client.get(f"{INTERNAL}/{protocol_id}")

    # Assert
    for response in (public, internal):
        assert response.headers[TRACE_ID_HEADER] == JOURNEY_TRACE_ID
        assert response.headers[PROTOCOL_ID_HEADER] == str(protocol_id)


async def test_new_search_answers_with_its_trace_and_protocol_and_publishes_in_the_journey(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Uma busca nova responde com o código de rastreamento gravado e o protocolo, e o pedido de
    busca sai na mesma jornada."""

    # Act
    response = await api_client.post(CONSULTAS, json={"placa": PLATE})

    # Assert
    (protocol,) = await store.list_protocols()
    (outbox_row,) = await store.outbox_rows()
    assert response.headers[TRACE_ID_HEADER] == protocol.trace_id
    assert response.headers[PROTOCOL_ID_HEADER] == str(protocol.id)
    assert str(outbox_row["traceparent"]).split("-")[1] == protocol.trace_id
    assert outbox_row["routing_key"] == str(protocol.id)


async def test_reused_search_answers_with_the_trace_of_the_old_protocol(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Quem consulta a placa de uma busca em andamento recebe o protocolo antigo e o código de
    rastreamento dele, sem criar outro protocolo."""

    # Arrange
    _, protocol_id = await seed_pending_search(store)

    # Act
    response = await api_client.post(CONSULTAS, json={"placa": PLATE})

    # Assert
    assert response.headers[TRACE_ID_HEADER] == JOURNEY_TRACE_ID
    assert response.headers[PROTOCOL_ID_HEADER] == str(protocol_id)
    assert len(await store.list_protocols()) == 1


async def test_cached_answer_starts_a_journey_and_logs_where_the_search_came_from(
    api_client: httpx.AsyncClient,
    store: SearchStore,
    cache: SearchCache,
    json_logs: pytest.LogCaptureFixture,
) -> None:
    """A resposta do cache é uma jornada nova, e o log traz o protocolo e o código de rastreamento
    da busca original."""

    # Arrange
    search_id = await store.add_search(
        status=SearchStatus.CONCLUIDA, provider_responded_at=PROVIDER_RESPONDED_AT
    )
    await store.add_debts(search_id, acceptance_debts())
    origin_protocol_id = await store.add_protocol(search_id, trace_id=JOURNEY_TRACE_ID)
    entry = CachedSearch.from_domain(search_id, PROVIDER_RESPONDED_AT, acceptance_debts())
    await cache.put(PLATE, entry, CACHE_TTL_SECONDS)

    # Act
    response = await api_client.post(CONSULTAS, json={"placa": PLATE})

    # Assert
    new_protocol = next(p for p in await store.list_protocols() if p.id != origin_protocol_id)
    assert response.headers[TRACE_ID_HEADER] == new_protocol.trace_id != JOURNEY_TRACE_ID
    assert response.headers[PROTOCOL_ID_HEADER] == str(new_protocol.id)
    (entry_log,) = json_entries(json_logs, "search_answered")
    assert entry_log["protocol_id"] == str(new_protocol.id)
    assert entry_log["trace_id"] == new_protocol.trace_id
    assert entry_log["origin_protocol_id"] == str(origin_protocol_id)
    assert entry_log["origin_trace_id"] == JOURNEY_TRACE_ID


async def test_answer_that_is_not_from_the_cache_has_no_origin_fields(
    services: Services, store: SearchStore, logs: pytest.LogCaptureFixture
) -> None:
    """Fora do cache o log da resposta não traz os campos de origem."""

    # Arrange
    await seed_pending_search(store)

    # Act
    await services.start_search.execute(PLATE)

    # Assert
    (record,) = records_named(logs, "search_answered")
    assert not hasattr(record, "origin_protocol_id")
    assert not hasattr(record, "origin_trace_id")


async def test_search_result_is_applied_inside_the_journey_of_its_first_protocol(
    services: Services, store: SearchStore, json_logs: pytest.LogCaptureFixture
) -> None:
    """Ao receber o resultado da busca, os logs saem com o código de rastreamento e o protocolo da
    primeira consulta da busca."""

    # Arrange
    search_id, protocol_id = await seed_pending_search(store)
    envelope = completed_envelope(completed_data(search_id))

    # Act
    with use_trace_context(new_trace_context()):
        await services.consumer.handle(envelope)
        joined = current_trace_context()

    # Assert
    assert joined is not None and joined.trace_id == JOURNEY_TRACE_ID
    (entry,) = json_entries(json_logs, "status_changed")
    assert entry["trace_id"] == JOURNEY_TRACE_ID
    assert entry["protocol_id"] == str(protocol_id)


async def test_expiry_by_the_sweep_is_logged_in_the_journey_and_does_not_leak(
    services: Services,
    store: SearchStore,
    now_provider: MutableNow,
    json_logs: pytest.LogCaptureFixture,
) -> None:
    """Quando a varredura encerra uma busca vencida, o log sai na jornada dela e a varredura volta
    ao próprio rastreamento."""

    # Arrange
    _, protocol_id = await seed_pending_search(store)
    now_provider.value = LATER

    # Act
    await services.undelivered_notifier.run_once()

    # Assert
    (entry,) = json_entries(json_logs, "status_changed")
    assert entry["trace_id"] == JOURNEY_TRACE_ID
    assert entry["protocol_id"] == str(protocol_id)
    assert "request_trace_id" not in entry
    assert current_trace_context() is None


async def test_notification_is_logged_with_the_trace_and_the_protocol(
    services: Services,
    store: SearchStore,
    now_provider: MutableNow,
    json_logs: pytest.LogCaptureFixture,
) -> None:
    """O aviso de resultado não entregue sai com o código de rastreamento e o protocolo da
    busca."""

    # Arrange
    search_id = await store.add_search(
        status=SearchStatus.CONCLUIDA, provider_responded_at=PROVIDER_RESPONDED_AT
    )
    protocol_id = await store.add_protocol(search_id, trace_id=JOURNEY_TRACE_ID)
    now_provider.value = LATER

    # Act
    sent = await services.undelivered_notifier.run_once()

    # Assert
    assert sent == 1
    (entry,) = json_entries(json_logs, "search_notification")
    assert entry["trace_id"] == JOURNEY_TRACE_ID
    assert entry["protocol_id"] == str(protocol_id)
    assert current_trace_context() is None


def test_background_scope_starts_in_the_journey_trace_without_a_request_trace(
    json_logs: pytest.LogCaptureFixture,
) -> None:
    """Sem rastreamento anterior (varredura), o bloco já nasce na jornada: nenhum log traz um
    ``request_trace_id`` que nunca existiu."""

    # Arrange
    journey = Journey(trace_id=JOURNEY_TRACE_ID, protocol_id=uuid4())

    # Act
    with journey_scope(journey):
        inside = current_trace_context()
        logging.getLogger("tests.journey").info("inside_scope")

    # Assert
    assert inside is not None and inside.trace_id == JOURNEY_TRACE_ID
    (entry,) = json_entries(json_logs, "inside_scope")
    assert entry["trace_id"] == JOURNEY_TRACE_ID
    assert entry["protocol_id"] == str(journey.protocol_id)
    assert "request_trace_id" not in entry
    assert current_trace_context() is None


def test_scope_inside_a_request_keeps_its_trace_as_request_trace_id(
    json_logs: pytest.LogCaptureFixture,
) -> None:
    """Com rastreamento anterior (requisição), ele continua nos logs como ``request_trace_id``."""

    # Arrange
    request_context = new_trace_context()
    journey = Journey(trace_id=JOURNEY_TRACE_ID, protocol_id=uuid4())

    # Act
    with use_trace_context(request_context):
        with journey_scope(journey):
            logging.getLogger("tests.journey").info("inside_scope")
        restored = current_trace_context()

    # Assert
    (entry,) = json_entries(json_logs, "inside_scope")
    assert entry["trace_id"] == JOURNEY_TRACE_ID
    assert entry["request_trace_id"] == request_context.trace_id
    assert restored == request_context


@pytest.mark.parametrize("trace_id", [None, "not-a-trace-id", "0" * 32])
def test_scope_without_a_valid_journey_trace_starts_a_fresh_trace(trace_id: str | None) -> None:
    """Sem ``trace_id`` válido na jornada, o bloco abre um rastreamento novo."""

    # Act
    with journey_scope(Journey(trace_id=trace_id)):
        inside = current_trace_context()

    # Assert
    assert inside is not None and inside.trace_id not in {trace_id, JOURNEY_TRACE_ID}
    assert current_trace_context() is None
