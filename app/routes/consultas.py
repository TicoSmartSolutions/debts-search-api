"""Public routes of the search (called through the ``api-gateway``): start and follow a query.

The answer has no ``pagamentos`` (the gateway adds it): 200 with the complete query, 202 with the
``protocolo`` and a ``mensagem`` while it is running, 400, 404 or 502 with the standard error body.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.routes.dependencies import FollowSearchDep, PresenterDep, StartSearchDep
from app.schemas import ConsultaPendenteResponse, ConsultaResponse, SearchRequest
from app.services.presenter import PublicAnswer

router = APIRouter(prefix="/api/v1/consultas", tags=["consultas"])

_RESPONSES = {
    200: {"model": ConsultaResponse, "description": "Query complete."},
    202: {"model": ConsultaPendenteResponse, "description": "Query still running."},
    502: {"description": "The providers could not answer."},
}


@router.post("", responses={**_RESPONSES, 400: {"description": "Invalid plate or body."}})
async def create_search(
    body: SearchRequest, start_search: StartSearchDep, presenter: PresenterDep
) -> JSONResponse:
    """Starts a query for the plate: 200 from the cache, otherwise 202 with the protocol at once."""

    view = await start_search.execute(body.placa)

    return _to_response(presenter.to_public(view))


@router.get("/{protocolo}", responses={**_RESPONSES, 404: {"description": "Unknown protocol."}})
async def get_search(
    protocolo: str, follow_search: FollowSearchDep, presenter: PresenterDep
) -> JSONResponse:
    """Follows a query by its protocol (no waiting)."""

    view = await follow_search.execute(protocolo)

    return _to_response(presenter.to_public(view))


def _to_response(answer: PublicAnswer) -> JSONResponse:
    """Serializes the answer (money as numbers) with its HTTP status."""

    return JSONResponse(status_code=answer.status_code, content=answer.body.model_dump(mode="json"))
