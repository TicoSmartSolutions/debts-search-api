"""Tests of the standard API errors and their handlers."""

import logging
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from app.errors import (
    ApiError,
    InvalidPlateApiError,
    ProtocolNotFoundError,
    SearchFailedError,
    _handle_api_error,
    register_error_handlers,
)
from fastapi import FastAPI
from pydantic import BaseModel
from starlette.requests import Request
from vehicle_debts_common.tracing import TRACE_ID_HEADER, TraceMiddleware

PROTOCOL_ID = "d379bf0c-245a-4b18-a532-d4a7d037d175"
SECRET_INPUT = "valor-que-nao-pode-aparecer"
TRACE_ID_LENGTH = 32


class Body(BaseModel):
    """Body used to trigger a validation error."""

    placa: str


def build_app(*, with_trace: bool = True) -> FastAPI:
    """Builds an app whose routes raise each kind of error."""

    application = FastAPI()
    if with_trace:
        application.add_middleware(TraceMiddleware)
    register_error_handlers(application)

    @application.get("/invalid-plate")
    async def invalid_plate() -> None:
        raise InvalidPlateApiError

    @application.get("/not-found")
    async def not_found() -> None:
        raise ProtocolNotFoundError

    @application.get("/failed")
    async def failed() -> None:
        raise SearchFailedError(PROTOCOL_ID)

    @application.get("/unexpected")
    async def unexpected() -> None:
        raise RuntimeError(SECRET_INPUT)

    @application.post("/validate")
    async def validate(body: Body) -> None:
        raise AssertionError("unreachable")

    return application


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    """Client of the app with the trace middleware."""

    transport = httpx.ASGITransport(app=build_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


async def test_invalid_plate_answers_400_with_the_standard_body(client: httpx.AsyncClient) -> None:
    """Quem digita uma placa inválida recebe o aviso do formato esperado, junto do código do
    trace."""

    # Arrange / Act
    response = await client.get("/invalid-plate")

    # Assert
    body = response.json()
    assert response.status_code == 400
    assert body["erro"]["codigo"] == "PLACA_INVALIDA"
    assert body["erro"]["mensagem"] == "Placa inválida. Use o formato AAA9999 ou AAA9A99."
    assert body["trace_id"] == response.headers[TRACE_ID_HEADER]
    assert "protocolo" not in body


async def test_unknown_protocol_answers_404(client: httpx.AsyncClient) -> None:
    """Um protocolo que não existe recebe o aviso de que a consulta não foi encontrada."""

    # Arrange / Act
    response = await client.get("/not-found")

    # Assert
    assert response.status_code == 404
    assert response.json()["erro"] == {
        "codigo": "CONSULTA_NAO_ENCONTRADA",
        "mensagem": "Consulta não encontrada.",
    }


async def test_failed_search_answers_502_and_gives_back_the_protocol(
    client: httpx.AsyncClient,
) -> None:
    """Quando os provedores falham, o cliente recebe o aviso de indisponibilidade e o protocolo da
    consulta."""

    # Arrange / Act
    response = await client.get("/failed")

    # Assert
    body = response.json()
    assert response.status_code == 502
    assert body["erro"]["codigo"] == "PROVEDORES_INDISPONIVEIS"
    assert body["protocolo"] == PROTOCOL_ID


async def test_malformed_request_answers_400_without_echoing_the_input(
    client: httpx.AsyncClient,
) -> None:
    """Um pedido mal formado recebe um aviso genérico, sem repetir o que o cliente enviou."""

    # Arrange
    payload = {"campo_errado": SECRET_INPUT}

    # Act
    response = await client.post("/validate", json=payload)

    # Assert
    assert response.status_code == 400
    assert response.json()["erro"] == {
        "codigo": "REQUISICAO_INVALIDA",
        "mensagem": "Requisição inválida.",
    }
    assert SECRET_INPUT not in response.text


async def test_unexpected_error_answers_500_without_leaking_details(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Um erro inesperado responde apenas "erro interno", e o detalhe fica só no registro do
    servidor."""

    # Arrange
    caplog.set_level(logging.ERROR)

    # Act
    response = await client.get("/unexpected")

    # Assert
    body = response.json()
    assert response.status_code == 500
    assert body["erro"] == {"codigo": "ERRO_INTERNO", "mensagem": "Erro interno."}
    assert body["trace_id"] is not None
    assert len(body["trace_id"]) == TRACE_ID_LENGTH
    assert SECRET_INPUT not in response.text
    record = next(item for item in caplog.records if item.message == "unhandled_error")
    assert record.error_type == "RuntimeError"  # type: ignore[attr-defined]


async def test_error_without_trace_middleware_has_no_trace_id() -> None:
    """Sem o rastreamento ativo, o erro sai normalmente, só que sem o código do trace."""

    # Arrange
    transport = httpx.ASGITransport(app=build_app(with_trace=False))

    # Act
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        response = await http_client.get("/not-found")

    # Assert
    assert response.status_code == 404
    assert response.json()["trace_id"] is None


def test_api_error_defaults_to_an_internal_error() -> None:
    """Um erro da API sem tipo próprio é tratado como erro interno, ligado ao protocolo
    informado."""

    # Arrange / Act
    error = ApiError(PROTOCOL_ID)

    # Assert
    assert (error.status_code, error.code, error.protocol_id) == (500, "ERRO_INTERNO", PROTOCOL_ID)


async def test_api_error_handler_does_not_swallow_other_exceptions() -> None:
    """O tratador de erros da API repassa qualquer erro que não seja da própria API."""

    # Arrange
    request = Request({"type": "http", "headers": [], "state": {}})

    # Act / Assert
    with pytest.raises(ValueError, match="other"):
        await _handle_api_error(request, ValueError("other"))
