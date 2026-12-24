"""Internal routes (never routed by the ``api-gateway``, RNF-1), consumed by the payments-api."""

from fastapi import APIRouter
from vehicle_debts_common.contracts.debts import InternalSearchResponse

from app.routes.dependencies import DeliverSearchDep, PresenterDep

router = APIRouter(prefix="/internal/v1/consultas", tags=["internal"])


@router.get("/{protocolo}", responses={404: {"description": "Unknown protocol."}})
async def get_internal_search(
    protocolo: str, deliver_search: DeliverSearchDep, presenter: PresenterDep
) -> InternalSearchResponse:
    """Returns the search as ``{protocolo, placa, status, provider_responded_at, debts}``.

    Every finished search carries ``provider_responded_at`` (it starts the validity of RN-11),
    including a plate without debts and a protocol answered from the cache.
    """

    view = await deliver_search.execute(protocolo)

    return presenter.to_internal(view)
