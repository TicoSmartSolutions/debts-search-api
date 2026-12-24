"""Late-payment interest (RN-3, RN-4, RN-5, RN-6): one Strategy per debt type, plus a registry.

Interest is computed on every response from the stored debt (without interest) and the business
date, so a cached result always leaves with the days overdue of the day. Nothing computed here is
ever persisted. The module is pure: the reference date is a parameter and the rates come from a
provider callable, so the domain knows neither the clock, the database nor the configuration.

Adding a debt type (RNF-8) means a new ``InterestStrategy`` registered in the
``InterestStrategyRegistry``; the existing strategies stay untouched.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import ClassVar

from vehicle_debts_common.contracts.enums import DebtType
from vehicle_debts_common.money import quantize_money

DEFAULT_IPVA_RATE_PER_DAY = Decimal("0.0033")
DEFAULT_IPVA_CAP_RATIO = Decimal("0.20")
DEFAULT_MULTA_RATE_PER_DAY = Decimal("0.01")


class UnsupportedDebtTypeError(LookupError):
    """Raised when no interest strategy is registered for a debt type."""


@dataclass(frozen=True, slots=True)
class InterestRates:
    """Simple daily interest parameters of one debt type.

    Attributes:
        rate_per_day: Fraction of the original amount charged per day overdue (0.0033 = 0.33%).
        cap_ratio: Maximum interest as a fraction of the original amount; ``None`` means no cap.
    """

    rate_per_day: Decimal
    cap_ratio: Decimal | None = None

    def __post_init__(self) -> None:
        """Rejects negative rates (a negative rate would reduce the debt)."""

        if self.rate_per_day < 0:
            raise ValueError("rate_per_day must not be negative.")

        if self.cap_ratio is not None and self.cap_ratio < 0:
            raise ValueError("cap_ratio must not be negative.")


RatesProvider = Callable[[], InterestRates]
"""Returns the current rates; lets the rates come from configuration without the domain knowing."""


@dataclass(frozen=True, slots=True)
class Debt:
    """A normalized debt as stored: always without interest."""

    type: DebtType
    original_amount: Decimal
    due_date: date
    fetcher: str
    family: str

    def __post_init__(self) -> None:
        """Rejects amounts that are not finite and strictly positive."""

        if not self.original_amount.is_finite() or self.original_amount <= 0:
            raise ValueError("original_amount must be a positive, finite amount.")


@dataclass(frozen=True, slots=True)
class UpdatedDebt:
    """A debt with its days overdue and updated amount at a reference date (never persisted)."""

    debt: Debt
    days_overdue: int
    updated_amount: Decimal


class InterestStrategy(ABC):
    """Interest rule of one debt type."""

    debt_type: ClassVar[DebtType]

    @abstractmethod
    def interest(self, original_amount: Decimal, days_overdue: int) -> Decimal:
        """Returns the interest for the days overdue, not rounded (rounded once, at the end).

        Args:
            original_amount: Amount without interest.
            days_overdue: Calendar days between the due date and the reference date (>= 0).
        """


class _CappedDailyInterest(InterestStrategy, ABC):
    """Simple daily interest over the original amount, with an optional cap."""

    def __init__(self, rates_provider: RatesProvider) -> None:
        """Creates the strategy.

        Args:
            rates_provider: Returns the rates at each calculation (configuration can change).
        """

        self._rates_provider = rates_provider

    def interest(self, original_amount: Decimal, days_overdue: int) -> Decimal:
        """Returns ``original * rate * days``, limited to ``original * cap_ratio`` when capped."""

        if days_overdue <= 0:
            return Decimal(0)

        rates = self._rates_provider()
        interest = original_amount * rates.rate_per_day * days_overdue
        if rates.cap_ratio is None:
            return interest

        return min(interest, original_amount * rates.cap_ratio)


class IpvaInterestStrategy(_CappedDailyInterest):
    """IPVA: 0.33% of the original amount per day, capped at 20% of the original (RN-3)."""

    debt_type = DebtType.IPVA


class MultaInterestStrategy(_CappedDailyInterest):
    """MULTA: 1% of the original amount per day, without cap (RN-4)."""

    debt_type = DebtType.MULTA


class InterestStrategyRegistry:
    """Registry of strategies by debt type (no ``if/elif`` per type)."""

    def __init__(self, strategies: Iterable[InterestStrategy] = ()) -> None:
        """Creates the registry with the given strategies.

        Raises:
            ValueError: If two strategies handle the same debt type.
        """

        self._strategies: dict[DebtType, InterestStrategy] = {}
        for strategy in strategies:
            self.register(strategy)

    def register(self, strategy: InterestStrategy) -> None:
        """Registers a strategy for its ``debt_type``.

        Raises:
            ValueError: If the debt type already has a strategy.
        """

        if strategy.debt_type in self._strategies:
            raise ValueError(
                f"An interest strategy is already registered for {strategy.debt_type}."
            )

        self._strategies[strategy.debt_type] = strategy

    def get(self, debt_type: DebtType) -> InterestStrategy:
        """Returns the strategy of a debt type.

        Raises:
            UnsupportedDebtTypeError: If none is registered.
        """

        strategy = self._strategies.get(debt_type)
        if strategy is None:
            raise UnsupportedDebtTypeError(f"No interest strategy for {debt_type}.")

        return strategy


def build_default_registry(
    ipva_rates: RatesProvider | None = None,
    multa_rates: RatesProvider | None = None,
) -> InterestStrategyRegistry:
    """Builds the IPVA and MULTA registry; without a provider, the code defaults are used."""

    ipva_provider = ipva_rates or (
        lambda: InterestRates(DEFAULT_IPVA_RATE_PER_DAY, DEFAULT_IPVA_CAP_RATIO)
    )
    multa_provider = multa_rates or (lambda: InterestRates(DEFAULT_MULTA_RATE_PER_DAY))

    return InterestStrategyRegistry(
        [IpvaInterestStrategy(ipva_provider), MultaInterestStrategy(multa_provider)]
    )


def calculate_days_overdue(due_date: date, reference_date: date) -> int:
    """Returns the calendar days from the due date to the reference date (0 when not overdue)."""

    return max(0, (reference_date - due_date).days)


def update_debt(
    debt: Debt, reference_date: date, registry: InterestStrategyRegistry
) -> UpdatedDebt:
    """Computes the days overdue and the updated amount of one debt (rounded once, half up).

    Raises:
        UnsupportedDebtTypeError: If the debt type has no registered strategy.
    """

    days_overdue = calculate_days_overdue(debt.due_date, reference_date)
    interest = registry.get(debt.type).interest(debt.original_amount, days_overdue)

    return UpdatedDebt(
        debt=debt,
        days_overdue=days_overdue,
        updated_amount=quantize_money(debt.original_amount + interest),
    )


def update_debts(
    debts: Iterable[Debt], reference_date: date, registry: InterestStrategyRegistry
) -> list[UpdatedDebt]:
    """Updates every debt at the reference date, keeping the input order."""

    return [update_debt(debt, reference_date, registry) for debt in debts]
