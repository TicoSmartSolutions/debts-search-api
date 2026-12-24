"""Standard API errors and their handlers (section 9.2).

Every error answers ``{"erro": {"codigo", "mensagem"}, "trace_id", "protocolo"}`` (``protocolo``
only when there is one). Use cases raise ``ApiError`` subclasses and the handlers turn them into
the standard body, so routes stay thin. Messages are PT-BR (the project has no i18n) and never
echo the rejected input.
"""

import logging
from typing import Any, ClassVar

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from vehicle_debts_common.tracing import TRACE_CONTEXT_STATE_KEY, current_trace_context

logger = logging.getLogger(__name__)

INTERNAL_ERROR_CODE = "ERRO_INTERNO"
VALIDATION_ERROR_CODE = "REQUISICAO_INVALIDA"


class ApiError(Exception):
    """An error with HTTP status, stable code and a message for the customer."""

    status_code: ClassVar[int] = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: ClassVar[str] = INTERNAL_ERROR_CODE
    message: ClassVar[str] = "Erro interno."

    def __init__(self, protocol_id: str | None = None) -> None:
        """Creates the error.

        Args:
            protocol_id: Protocol of the search the error is about, when there is one.
        """

        super().__init__(self.code)
        self.protocol_id = protocol_id


class InvalidPlateApiError(ApiError):
    """The plate is not in the ``AAA9999`` or ``AAA9A99`` format."""

    status_code = status.HTTP_400_BAD_REQUEST
    code = "PLACA_INVALIDA"
    message = "Placa inválida. Use o formato AAA9999 ou AAA9A99."


class ProtocolNotFoundError(ApiError):
    """The protocol is unknown."""

    status_code = status.HTTP_404_NOT_FOUND
    code = "CONSULTA_NAO_ENCONTRADA"
    message = "Consulta não encontrada."


class SearchFailedError(ApiError):
    """The providers could not answer the search (status ``ERRO``)."""

    status_code = status.HTTP_502_BAD_GATEWAY
    code = "PROVEDORES_INDISPONIVEIS"
    message = "Não foi possível consultar os débitos agora. Tente novamente em instantes."


def register_error_handlers(app: FastAPI) -> None:
    """Registers the handlers that produce the standard error body."""

    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    protocol_id: str | None = None,
) -> JSONResponse:
    """Builds the standard error response with the current ``trace_id``."""

    body: dict[str, Any] = {
        "erro": {"codigo": code, "mensagem": message},
        "trace_id": _trace_id(request),
    }
    if protocol_id is not None:
        body["protocolo"] = protocol_id

    return JSONResponse(status_code=status_code, content=body)


async def _handle_api_error(request: Request, error: Exception) -> JSONResponse:
    """Answers a known ``ApiError``."""

    if not isinstance(error, ApiError):
        raise error

    return error_response(request, error.status_code, error.code, error.message, error.protocol_id)


async def _handle_validation_error(request: Request, error: Exception) -> JSONResponse:
    """Answers a malformed request with 400 (the public contract), without echoing the input."""

    return error_response(
        request,
        status.HTTP_400_BAD_REQUEST,
        VALIDATION_ERROR_CODE,
        "Requisição inválida.",
    )


async def _handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Logs an unexpected error and answers 500 without leaking details."""

    logger.error("unhandled_error", extra={"error_type": type(error).__name__}, exc_info=error)

    return error_response(
        request, status.HTTP_500_INTERNAL_SERVER_ERROR, INTERNAL_ERROR_CODE, ApiError.message
    )


def _trace_id(request: Request) -> str | None:
    """Returns the trace id of the request (the 500 handler runs outside the trace context)."""

    context = getattr(request.state, TRACE_CONTEXT_STATE_KEY, None) or current_trace_context()

    return context.trace_id if context is not None else None
