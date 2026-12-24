"""Tests of the internal route consumed by the payments service."""

from uuid import UUID, uuid4

import httpx
import pytest
from app.cache import CachedSearch, SearchCache
from vehicle_debts_common.contracts.enums import SearchStatus

from tests.factories import (
    FAMILY,
    FETCHER,
    OTHER_PLATE,
    PLATE,
    PROVIDER_RESPONDED_AT,
    acceptance_debts,
)
from tests.store import SearchStore

INTERNAL = "/internal/v1/consultas"
PROVIDER_RESPONDED_AT_TEXT = "2024-05-10T11:59:58Z"
CACHE_TTL_SECONDS = 600


async def test_completed_search_is_delivered_with_fetcher_family_and_answer_time(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """O sistema de pagamentos recebe cada débito com o provedor, a família e a hora em que o
    provedor respondeu."""

    # Arrange
    _, protocol_id = await store.add_completed_search()

    # Act
    response = await api_client.get(f"{INTERNAL}/{protocol_id}")

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "protocolo": str(protocol_id),
        "placa": PLATE,
        "status": "CONCLUIDA",
        "provider_responded_at": PROVIDER_RESPONDED_AT_TEXT,
        "debts": [
            {
                "type": "IPVA",
                "original_amount": "1500.00",
                "updated_amount": "1800.00",
                "due_date": "2024-01-10",
                "days_overdue": 121,
                "fetcher": FETCHER,
                "family": FAMILY,
            },
            {
                "type": "MULTA",
                "original_amount": "300.50",
                "updated_amount": "555.93",
                "due_date": "2024-02-15",
                "days_overdue": 85,
                "fetcher": FETCHER,
                "family": FAMILY,
            },
        ],
    }


async def test_clean_plate_is_delivered_with_the_answer_time(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Uma placa sem débitos também é entregue com a hora da resposta, que inicia o prazo do
    pedido."""

    # Arrange
    _, protocol_id = await store.add_completed_search(OTHER_PLATE, debts=[])

    # Act
    response = await api_client.get(f"{INTERNAL}/{protocol_id}")

    # Assert
    body = response.json()
    assert response.status_code == 200
    assert body["debts"] == []
    assert body["provider_responded_at"] == PROVIDER_RESPONDED_AT_TEXT


@pytest.mark.parametrize("status", [SearchStatus.PENDENTE, SearchStatus.ERRO])
async def test_unfinished_search_is_delivered_without_debts_and_without_answer_time(
    api_client: httpx.AsyncClient, store: SearchStore, status: SearchStatus
) -> None:
    """Uma consulta em andamento ou com erro é entregue sem débitos e sem hora de resposta."""

    # Arrange
    search_id = await store.add_search(status=status)
    protocol_id = await store.add_protocol(search_id)

    # Act
    response = await api_client.get(f"{INTERNAL}/{protocol_id}")

    # Assert
    body = response.json()
    assert response.status_code == 200
    assert (body["status"], body["debts"], body["provider_responded_at"]) == (status, [], None)


async def test_protocol_answered_from_the_cache_is_delivered_with_the_original_answer_time(
    api_client: httpx.AsyncClient, store: SearchStore, cache: SearchCache
) -> None:
    """Um protocolo respondido pelo cache é entregue com a hora da resposta original do
    provedor."""

    # Arrange
    search_id, _ = await store.add_completed_search()
    entry = CachedSearch.from_domain(search_id, PROVIDER_RESPONDED_AT, acceptance_debts())
    await cache.put(PLATE, entry, CACHE_TTL_SECONDS)
    cached_protocol = (await api_client.post("/api/v1/consultas", json={"placa": PLATE})).json()[
        "protocolo"
    ]

    # Act
    response = await api_client.get(f"{INTERNAL}/{cached_protocol}")

    # Assert
    body = response.json()
    assert response.status_code == 200
    assert UUID(body["protocolo"]) == UUID(cached_protocol)
    assert body["provider_responded_at"] == PROVIDER_RESPONDED_AT_TEXT
    assert [debt["fetcher"] for debt in body["debts"]] == [FETCHER, FETCHER]


@pytest.mark.parametrize("protocol", [str(uuid4()), "abc"])
async def test_unknown_protocol_answers_404(api_client: httpx.AsyncClient, protocol: str) -> None:
    """Pedir uma consulta que não existe, ou com protocolo inválido, recebe o aviso de não
    encontrada."""

    # Act
    response = await api_client.get(f"{INTERNAL}/{protocol}")

    # Assert
    assert response.status_code == 404
    assert response.json()["erro"]["codigo"] == "CONSULTA_NAO_ENCONTRADA"
