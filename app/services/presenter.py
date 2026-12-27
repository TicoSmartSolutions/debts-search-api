"""Turns a ``SearchView`` into the public and the internal responses (RF-4).

Interest, days overdue and the summary are calculated here, on every response, at the business
date of the injected clock (``REFERENCE_DATE`` or today in ``America/Sao_Paulo``). The view holds
debts without interest, so a cached or stored result always leaves with the days overdue of the
day. Nothing computed here is persisted.
"""

from dataclasses import dataclass
from typing import Final

from fastapi import status
from vehicle_debts_common.clock import Clock
from vehicle_debts_common.contracts.debts import InternalDebt, InternalSearchResponse
from vehicle_debts_common.contracts.enums import SearchStatus

from app.domain.interest import InterestStrategyRegistry, UpdatedDebt, update_debts
from app.domain.summary import summarize
from app.errors import SearchFailedError
from app.schemas import (
    ConsultaPendenteResponse,
    ConsultaResponse,
    DebitoResponse,
    ResumoResponse,
)
from app.services.search_view import SearchView

NEW_SEARCH_MESSAGE: Final = "Em breve você será notificado quando seus débitos estiverem prontos."
SEARCH_IN_PROGRESS_MESSAGE: Final = (
    "Sua consulta já está em andamento. Em breve você será notificado."
)


@dataclass(frozen=True, slots=True)
class PublicAnswer:
    """The HTTP status and the body of a public response."""

    status_code: int
    body: ConsultaResponse | ConsultaPendenteResponse


class SearchPresenter:
    """Builds responses from views, with the interest rules of the registry."""

    def __init__(self, clock: Clock, registry: InterestStrategyRegistry) -> None:
        """Creates the presenter.

        Args:
            clock: Source of the business date (``today()``).
            registry: Interest strategy per debt type.
        """

        self._clock = clock
        self._registry = registry

    def to_public(self, view: SearchView) -> PublicAnswer:
        """Builds the public answer: 200 (complete) or 202 (pending, protocol and message).

        Raises:
            SearchFailedError: If the search ended in ``ERRO`` (HTTP 502, with the protocol).
        """

        protocol = str(view.protocol_id)
        if view.status == SearchStatus.ERRO:
            raise SearchFailedError(protocol)

        if view.status == SearchStatus.PENDENTE:
            message = NEW_SEARCH_MESSAGE if view.newly_started else SEARCH_IN_PROGRESS_MESSAGE
            body = ConsultaPendenteResponse(protocolo=protocol, mensagem=message)
            return PublicAnswer(status.HTTP_202_ACCEPTED, body)

        updated = self._update(view)
        summary = summarize(updated)
        body = ConsultaResponse(
            protocolo=protocol,
            placa=view.plate,
            debitos=[_to_public_debt(item) for item in updated],
            resumo=ResumoResponse(
                total_original=summary.total_original, total_atualizado=summary.total_updated
            ),
        )

        return PublicAnswer(status.HTTP_200_OK, body)

    def to_internal(self, view: SearchView) -> InternalSearchResponse:
        """Builds the internal response, whatever the status (debts only when completed)."""

        return InternalSearchResponse(
            protocolo=str(view.protocol_id),
            placa=view.plate,
            status=view.status,
            provider_responded_at=view.provider_responded_at,
            debts=[_to_internal_debt(item) for item in self._update(view)],
        )

    def _update(self, view: SearchView) -> list[UpdatedDebt]:
        """Calculates the days overdue and the updated amount at the business date."""

        return update_debts(view.debts, self._clock.today(), self._registry)


def _to_public_debt(item: UpdatedDebt) -> DebitoResponse:
    """Maps an updated debt to the public schema (the fetcher is not exposed)."""

    return DebitoResponse(
        tipo=item.debt.type,
        valor_original=item.debt.original_amount,
        valor_atualizado=item.updated_amount,
        vencimento=item.debt.due_date,
        dias_atraso=item.days_overdue,
    )


def _to_internal_debt(item: UpdatedDebt) -> InternalDebt:
    """Maps an updated debt to the internal contract (with fetcher and family)."""

    return InternalDebt(
        type=item.debt.type,
        original_amount=item.debt.original_amount,
        updated_amount=item.updated_amount,
        due_date=item.debt.due_date,
        days_overdue=item.days_overdue,
        fetcher=item.debt.fetcher,
        family=item.debt.family,
    )
