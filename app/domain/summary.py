"""Summary of a search response (RF-4): totals of the original and the updated amounts."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from vehicle_debts_common.money import quantize_money

from app.domain.interest import UpdatedDebt


@dataclass(frozen=True, slots=True)
class Summary:
    """Totals of a response: ``total_original`` and ``total_atualizado`` of the public API."""

    total_original: Decimal
    total_updated: Decimal


def summarize(updated_debts: Iterable[UpdatedDebt]) -> Summary:
    """Sums the original and updated amounts (a plate without debts has zero totals)."""

    total_original = Decimal(0)
    total_updated = Decimal(0)

    for updated in updated_debts:
        total_original += updated.debt.original_amount
        total_updated += updated.updated_amount

    return Summary(
        total_original=quantize_money(total_original),
        total_updated=quantize_money(total_updated),
    )
