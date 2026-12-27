"""Constants and builders shared by the tests (plates, dates, debts and
``debts.search.completed``)."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.interest import Debt
from vehicle_debts_common.contracts.enums import DebtType, SearchOutcome
from vehicle_debts_common.contracts.events import (
    DEBTS_SEARCH_COMPLETED,
    DebtsSearchCompletedData,
    FoundDebt,
    RawResponse,
)
from vehicle_debts_common.messaging.ports import Envelope

PLATE = "ABC1234"
OTHER_PLATE = "XYZ9A87"
FETCHER = "provider-a"
FAMILY = "provider-a"

REFERENCE_DATE = date(2024, 5, 10)  # Business date of the acceptance numbers of the task.
NOW = datetime(2024, 5, 10, 12, 0, tzinfo=UTC)
PROVIDER_RESPONDED_AT = NOW - timedelta(seconds=2)
SEARCH_DEADLINE_SECONDS = 300  # Code default of ``search.deadline_seconds``.

IPVA_AMOUNT = Decimal("1500.00")
IPVA_DUE_DATE = date(2024, 1, 10)
IPVA_UPDATED_AMOUNT = Decimal("1800.00")
IPVA_DAYS_OVERDUE = 121
MULTA_AMOUNT = Decimal("300.50")
MULTA_DUE_DATE = date(2024, 2, 15)
MULTA_UPDATED_AMOUNT = Decimal("555.93")
MULTA_DAYS_OVERDUE = 85
TOTAL_ORIGINAL = Decimal("1800.50")
TOTAL_UPDATED = Decimal("2355.93")


def make_debt(
    debt_type: DebtType = DebtType.IPVA,
    amount: Decimal = IPVA_AMOUNT,
    due_date: date = IPVA_DUE_DATE,
    fetcher: str = FETCHER,
    family: str = FAMILY,
) -> Debt:
    """Builds a domain debt (defaults to the IPVA of the task acceptance numbers)."""

    return Debt(
        type=debt_type, original_amount=amount, due_date=due_date, fetcher=fetcher, family=family
    )


def make_multa(fetcher: str = FETCHER, family: str = FAMILY) -> Debt:
    """Builds the MULTA of the task acceptance numbers."""

    return make_debt(DebtType.MULTA, MULTA_AMOUNT, MULTA_DUE_DATE, fetcher, family)


def acceptance_debts() -> list[Debt]:
    """Returns the two debts of the task acceptance numbers (IPVA and MULTA)."""

    return [make_debt(), make_multa()]


def to_found_debt(debt: Debt) -> FoundDebt:
    """Converts a domain debt to the event contract."""

    return FoundDebt(
        type=debt.type,
        original_amount=debt.original_amount,
        due_date=debt.due_date,
        fetcher=debt.fetcher,
        family=debt.family,
    )


def make_raw_response(fetcher: str = FETCHER, attempt: int = 1) -> RawResponse:
    """Builds the raw response of one fetcher attempt."""

    return RawResponse(
        fetcher=fetcher,
        attempt=attempt,
        status_code=200,
        content_type="application/json",
        body='{"debitos": []}',
        received_at=PROVIDER_RESPONDED_AT,
    )


def completed_data(
    search_id: UUID | str,
    *,
    status: SearchOutcome = SearchOutcome.SUCCESS,
    debts: Sequence[Debt] | None = None,
    provider_responded_at: datetime | None = PROVIDER_RESPONDED_AT,
    plate: str = PLATE,
    raw_responses: Sequence[RawResponse] = (),
) -> DebtsSearchCompletedData:
    """Builds the payload of ``debts.search.completed`` (acceptance debts by default)."""

    found = acceptance_debts() if debts is None else debts

    return DebtsSearchCompletedData(
        search_id=str(search_id),
        plate=plate,
        status=status,
        provider_responded_at=provider_responded_at,
        debts=[to_found_debt(debt) for debt in found],
        raw_responses=list(raw_responses),
    )


def failed_data(search_id: UUID | str, plate: str = PLATE) -> DebtsSearchCompletedData:
    """Builds the payload of a search that the providers could not answer."""

    return completed_data(
        search_id,
        status=SearchOutcome.FAILED,
        debts=[],
        provider_responded_at=None,
        plate=plate,
    )


def completed_envelope(data: DebtsSearchCompletedData, event_id: UUID | None = None) -> Envelope:
    """Wraps the payload in an envelope (a fixed ``event_id`` simulates a redelivery)."""

    return Envelope.create(
        DEBTS_SEARCH_COMPLETED,
        data.to_data(),
        occurred_at=NOW,
        event_id=event_id or uuid4(),
    )
