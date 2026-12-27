"""Public request and response schemas (exactly the fields of the ``task.pdf`` plus ``protocolo``).

Money leaves as a JSON number with 2 decimals (``PublicMoney``, decision 13) and dates as
``AAAA-MM-DD``. This API never returns ``pagamentos``: the ``api-gateway`` adds it.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from vehicle_debts_common.contracts.enums import DebtType
from vehicle_debts_common.money import PublicMoney

MAX_PLATE_INPUT_LENGTH = 16  # Generous for "ABC-1234" with spaces; the plate is validated later.


class SearchRequest(BaseModel):
    """Body of ``POST /api/v1/consultas``."""

    model_config = ConfigDict(extra="ignore")

    placa: str = Field(min_length=1, max_length=MAX_PLATE_INPUT_LENGTH)


class DebitoResponse(BaseModel):
    """One debt, with the interest calculated at the business date."""

    tipo: DebtType
    valor_original: PublicMoney
    valor_atualizado: PublicMoney
    vencimento: date
    dias_atraso: int


class ResumoResponse(BaseModel):
    """Totals of the debts of a response."""

    total_original: PublicMoney
    total_atualizado: PublicMoney


class ConsultaResponse(BaseModel):
    """A completed query (HTTP 200)."""

    protocolo: str
    placa: str
    debitos: list[DebitoResponse]
    resumo: ResumoResponse


class ConsultaPendenteResponse(BaseModel):
    """A query still running (HTTP 202): the protocol and a message for the user."""

    protocolo: str
    mensagem: str
