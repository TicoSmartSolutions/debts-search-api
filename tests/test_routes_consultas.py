"""Tests of the public routes: start a query and follow it by its protocol."""

import asyncio
from uuid import UUID, uuid4

import httpx
import pytest
from app.cache import CachedSearch, SearchCache
from app.config import LONG_POLL_SECONDS
from app.container import Services
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.tracing import TRACE_ID_HEADER

from tests.conftest import MutableNow, SetConfig
from tests.factories import (
    NOW,
    OTHER_PLATE,
    PLATE,
    PROVIDER_RESPONDED_AT,
    SEARCH_DEADLINE_SECONDS,
    TOTAL_ORIGINAL,
    TOTAL_UPDATED,
    acceptance_debts,
)
from tests.helpers import deliver_success, wait_for_pending_search
from tests.store import SearchStore

CONSULTAS = "/api/v1/consultas"
CACHE_TTL_SECONDS = 600
ACCEPTANCE_DEBTS = [
    {
        "tipo": "IPVA",
        "valor_original": 1500.0,
        "valor_atualizado": 1800.0,
        "vencimento": "2024-01-10",
        "dias_atraso": 121,
    },
    {
        "tipo": "MULTA",
        "valor_original": 300.5,
        "valor_atualizado": 555.93,
        "vencimento": "2024-02-15",
        "dias_atraso": 85,
    },
]
ACCEPTANCE_SUMMARY = {
    "total_original": float(TOTAL_ORIGINAL),
    "total_atualizado": float(TOTAL_UPDATED),
}


async def post_search(client: httpx.AsyncClient, plate: object = PLATE) -> httpx.Response:
    """Starts a query for the plate."""

    return await client.post(CONSULTAS, json={"placa": plate})


async def seed_cached_result(store: SearchStore, cache: SearchCache) -> UUID:
    """Stores a completed search and its cache entry; returns the search id."""

    search_id, _ = await store.add_completed_search()
    entry = CachedSearch.from_domain(search_id, PROVIDER_RESPONDED_AT, acceptance_debts())
    await cache.put(PLATE, entry, CACHE_TTL_SECONDS)

    return search_id


async def test_health_answers_ok(api_client: httpx.AsyncClient) -> None:
    """O serviço informa que está de pé para quem o verifica."""

    # Act
    response = await api_client.get("/health")

    # Assert
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_query_of_a_cached_plate_answers_with_the_acceptance_numbers(
    api_client: httpx.AsyncClient, store: SearchStore, cache: SearchCache
) -> None:
    """Quem consulta uma placa já pesquisada recebe os débitos com juros: 1.800,00 de IPVA e 555,93
    de multa."""

    # Arrange
    await seed_cached_result(store, cache)

    # Act
    response = await post_search(api_client)

    # Assert
    body = response.json()
    assert response.status_code == 200
    assert body["placa"] == PLATE
    assert body["debitos"] == ACCEPTANCE_DEBTS
    assert body["resumo"] == ACCEPTANCE_SUMMARY
    assert "pagamentos" not in body
    assert UUID(body["protocolo"])


@pytest.mark.usefixtures("no_wait")
async def test_first_query_without_result_yet_answers_with_the_protocol_only(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Se os provedores ainda não responderam, o cliente recebe apenas o protocolo para
    acompanhar."""

    # Act
    response = await post_search(api_client, "abc-1234")

    # Assert
    body = response.json()
    assert response.status_code == 202
    assert list(body) == ["protocolo"]
    (protocol,) = await store.list_protocols()
    assert str(protocol.id) == body["protocolo"]
    assert protocol.plate == PLATE


@pytest.mark.usefixtures("no_wait")
async def test_trace_of_the_request_is_kept_on_the_protocol(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """O código de rastreamento devolvido ao cliente é o mesmo guardado no protocolo, para
    investigação."""

    # Act
    response = await post_search(api_client)

    # Assert
    (protocol,) = await store.list_protocols()
    assert response.headers[TRACE_ID_HEADER] == protocol.trace_id


async def test_result_that_arrives_during_the_wait_answers_the_same_request(
    api_client: httpx.AsyncClient,
    store: SearchStore,
    services: Services,
    set_config: SetConfig,
) -> None:
    """Se os provedores respondem enquanto o cliente espera, a mesma chamada já traz os
    débitos."""

    # Arrange
    await set_config(LONG_POLL_SECONDS, 5)
    request = asyncio.create_task(post_search(api_client))
    search_id = await wait_for_pending_search(store)

    # Act
    await deliver_success(services.consumer, search_id)
    response = await request

    # Assert
    assert response.status_code == 200
    assert response.json()["debitos"] == ACCEPTANCE_DEBTS
    assert response.json()["resumo"] == ACCEPTANCE_SUMMARY


@pytest.mark.parametrize("plate", ["ABC12", "1234567", "ABC 123", "ABÇ1234"])
async def test_invalid_plate_answers_400_with_the_plate_message(
    api_client: httpx.AsyncClient, store: SearchStore, plate: str
) -> None:
    """Quem envia uma placa fora do formato recebe o aviso de placa inválida e nada é criado."""

    # Act
    response = await post_search(api_client, plate)

    # Assert
    body = response.json()
    assert response.status_code == 400
    assert body["erro"]["codigo"] == "PLACA_INVALIDA"
    assert body["trace_id"] == response.headers[TRACE_ID_HEADER]
    assert await store.list_protocols() == []


@pytest.mark.parametrize(
    "payload",
    [{}, {"placa": ""}, {"placa": "A" * 17}, {"placa": 1234567}, {"placa": None}, ["ABC1234"]],
)
async def test_malformed_body_answers_400_with_the_standard_error(
    api_client: httpx.AsyncClient, store: SearchStore, payload: object
) -> None:
    """Um corpo sem a placa, vazio, grande demais ou de tipo errado recebe o aviso de requisição
    inválida."""

    # Act
    response = await api_client.post(CONSULTAS, json=payload)

    # Assert
    body = response.json()
    assert response.status_code == 400
    assert body["erro"]["codigo"] == "REQUISICAO_INVALIDA"
    assert body["trace_id"] == response.headers[TRACE_ID_HEADER]
    assert await store.list_protocols() == []


async def test_body_that_is_not_json_answers_400(api_client: httpx.AsyncClient) -> None:
    """Um corpo que nem é um JSON válido recebe o aviso de requisição inválida."""

    # Act
    response = await api_client.post(
        CONSULTAS, content=b"placa=ABC1234", headers={"content-type": "application/json"}
    )

    # Assert
    assert response.status_code == 400
    assert response.json()["erro"]["codigo"] == "REQUISICAO_INVALIDA"


@pytest.mark.usefixtures("no_wait")
async def test_failed_search_answers_502_with_the_protocol(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Quando os provedores não conseguem responder, o cliente recebe o aviso e o protocolo da
    consulta."""

    # Arrange
    search_id = await store.add_search(status=SearchStatus.ERRO)
    protocol_id = await store.add_protocol(search_id)

    # Act
    response = await api_client.get(f"{CONSULTAS}/{protocol_id}")

    # Assert
    body = response.json()
    assert response.status_code == 502
    assert body["erro"]["codigo"] == "PROVEDORES_INDISPONIVEIS"
    assert body["protocolo"] == str(protocol_id)


async def test_following_a_completed_query_answers_with_the_debts(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Quem acompanha uma consulta concluída recebe os débitos e os totais."""

    # Arrange
    _, protocol_id = await store.add_completed_search()

    # Act
    response = await api_client.get(f"{CONSULTAS}/{protocol_id}")

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "protocolo": str(protocol_id),
        "placa": PLATE,
        "debitos": ACCEPTANCE_DEBTS,
        "resumo": ACCEPTANCE_SUMMARY,
    }


async def test_following_a_clean_plate_answers_with_no_debts(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Uma placa sem débitos é acompanhada como consulta completa, sem débitos e com totais
    zerados."""

    # Arrange
    _, protocol_id = await store.add_completed_search(OTHER_PLATE, debts=[])

    # Act
    response = await api_client.get(f"{CONSULTAS}/{protocol_id}")

    # Assert
    assert response.status_code == 200
    assert response.json()["debitos"] == []
    assert response.json()["resumo"] == {"total_original": 0.0, "total_atualizado": 0.0}


async def test_following_a_query_in_progress_answers_with_the_protocol_only(
    api_client: httpx.AsyncClient, store: SearchStore
) -> None:
    """Quem acompanha uma consulta ainda em andamento recebe só o protocolo."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)

    # Act
    response = await api_client.get(f"{CONSULTAS}/{protocol_id}")

    # Assert
    assert response.status_code == 202
    assert response.json() == {"protocolo": str(protocol_id)}


async def test_following_a_query_past_its_deadline_answers_with_the_failure(
    api_client: httpx.AsyncClient, store: SearchStore, now_provider: MutableNow
) -> None:
    """Se a consulta passou do prazo, o acompanhamento mostra a falha em vez de pedir espera para
    sempre."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)
    now_provider.value = NOW.replace(second=SEARCH_DEADLINE_SECONDS + 1)

    # Act
    response = await api_client.get(f"{CONSULTAS}/{protocol_id}")

    # Assert
    assert response.status_code == 502
    assert response.json()["protocolo"] == str(protocol_id)
    assert (await store.get_search(search_id)).status == SearchStatus.ERRO


@pytest.mark.parametrize("protocol", [str(uuid4()), "abc", "123"])
async def test_unknown_protocol_answers_404(api_client: httpx.AsyncClient, protocol: str) -> None:
    """Um protocolo que não existe, ou escrito de forma inválida, recebe o aviso de consulta não
    encontrada."""

    # Act
    response = await api_client.get(f"{CONSULTAS}/{protocol}")

    # Assert
    body = response.json()
    assert response.status_code == 404
    assert body["erro"]["codigo"] == "CONSULTA_NAO_ENCONTRADA"
    assert body["trace_id"] == response.headers[TRACE_ID_HEADER]
