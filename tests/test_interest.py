"""Tests of the late-payment interest rules (Strategy per debt type) and the registry."""

from datetime import date
from decimal import Decimal

import pytest
from app.domain.interest import (
    DEFAULT_IPVA_CAP_RATIO,
    DEFAULT_IPVA_RATE_PER_DAY,
    DEFAULT_MULTA_RATE_PER_DAY,
    Debt,
    InterestRates,
    InterestStrategy,
    InterestStrategyRegistry,
    IpvaInterestStrategy,
    MultaInterestStrategy,
    UnsupportedDebtTypeError,
    build_default_registry,
    calculate_days_overdue,
    update_debt,
    update_debts,
)
from vehicle_debts_common.contracts.enums import DebtType

from tests.factories import (
    IPVA_DAYS_OVERDUE,
    IPVA_UPDATED_AMOUNT,
    MULTA_DAYS_OVERDUE,
    MULTA_UPDATED_AMOUNT,
    REFERENCE_DATE,
    acceptance_debts,
    make_debt,
    make_multa,
)


@pytest.fixture
def registry() -> InterestStrategyRegistry:
    """Registry with the default IPVA and MULTA rules."""

    return build_default_registry()


def test_ipva_interest_is_limited_to_twenty_percent_of_the_original(
    registry: InterestStrategyRegistry,
) -> None:
    """O IPVA de 1500,00 vencido há 121 dias teria 598,95 de juros, mas o teto de 20% o limita e o
    valor atualizado fica 1800,00."""

    # Arrange
    ipva = make_debt()

    # Act
    updated = update_debt(ipva, REFERENCE_DATE, registry)

    # Assert
    assert updated.days_overdue == IPVA_DAYS_OVERDUE
    assert updated.updated_amount == IPVA_UPDATED_AMOUNT
    assert str(updated.updated_amount) == "1800.00"


def test_multa_interest_has_no_cap_and_rounds_half_up(
    registry: InterestStrategyRegistry,
) -> None:
    """A multa de 300,50 vencida há 85 dias paga 1% ao dia sem teto e o valor atualizado fica
    555,93."""

    # Arrange
    multa = make_multa()

    # Act
    updated = update_debt(multa, REFERENCE_DATE, registry)

    # Assert
    assert updated.days_overdue == MULTA_DAYS_OVERDUE
    assert updated.updated_amount == MULTA_UPDATED_AMOUNT


def test_ipva_below_the_cap_pays_the_full_daily_interest(
    registry: InterestStrategyRegistry,
) -> None:
    """Um IPVA vencido há poucos dias paga os juros diários inteiros, pois ainda não chegou ao
    teto."""

    # Arrange
    ipva = make_debt(amount=Decimal("1000.00"), due_date=date(2024, 5, 1))

    # Act
    updated = update_debt(ipva, REFERENCE_DATE, registry)

    # Assert
    assert updated.days_overdue == 9
    assert updated.updated_amount == Decimal("1029.70")


def test_multa_overdue_for_a_year_is_not_capped(registry: InterestStrategyRegistry) -> None:
    """Uma multa vencida há mais de um ano continua somando juros, sem nenhum limite."""

    # Arrange
    multa = make_debt(DebtType.MULTA, Decimal("100.00"), date(2023, 5, 10))

    # Act
    updated = update_debt(multa, REFERENCE_DATE, registry)

    # Assert
    assert updated.days_overdue == 366
    assert updated.updated_amount == Decimal("466.00")


@pytest.mark.parametrize("debt_type", [DebtType.IPVA, DebtType.MULTA])
def test_debt_due_in_the_future_has_no_interest(
    registry: InterestStrategyRegistry, debt_type: DebtType
) -> None:
    """Um débito que ainda vai vencer não tem dias de atraso nem juros."""

    # Arrange
    debt = make_debt(debt_type, Decimal("500.00"), date(2024, 6, 10))

    # Act
    updated = update_debt(debt, REFERENCE_DATE, registry)

    # Assert
    assert updated.days_overdue == 0
    assert updated.updated_amount == Decimal("500.00")


def test_debt_due_today_has_no_interest(registry: InterestStrategyRegistry) -> None:
    """Um débito que vence hoje ainda não tem juros."""

    # Arrange
    debt = make_multa()
    due_today = make_debt(DebtType.MULTA, debt.original_amount, REFERENCE_DATE)

    # Act
    updated = update_debt(due_today, REFERENCE_DATE, registry)

    # Assert
    assert updated.days_overdue == 0
    assert updated.updated_amount == Decimal("300.50")


@pytest.mark.parametrize(
    ("due_date", "expected_days"),
    [
        (date(2024, 5, 9), 1),
        (date(2024, 5, 10), 0),
        (date(2024, 5, 11), 0),
        (date(2024, 1, 10), 121),
        (date(2023, 5, 10), 366),
    ],
)
def test_days_overdue_are_calendar_days_and_never_negative(
    due_date: date, expected_days: int
) -> None:
    """Os dias de atraso são dias corridos entre o vencimento e a data de referência, nunca
    negativos."""

    # Arrange
    reference = REFERENCE_DATE

    # Act
    days = calculate_days_overdue(due_date, reference)

    # Assert
    assert days == expected_days


def test_updating_a_list_keeps_the_order_and_the_original_debts(
    registry: InterestStrategyRegistry,
) -> None:
    """Ao atualizar vários débitos, cada um sai na mesma ordem em que entrou e sem alterar o valor
    original."""

    # Arrange
    debts = acceptance_debts()

    # Act
    updated = update_debts(debts, REFERENCE_DATE, registry)

    # Assert
    assert [item.debt for item in updated] == debts
    assert [item.updated_amount for item in updated] == [IPVA_UPDATED_AMOUNT, MULTA_UPDATED_AMOUNT]


def test_the_rates_are_read_again_at_every_calculation() -> None:
    """Se a taxa configurada mudar, o cálculo seguinte já usa a taxa nova."""

    # Arrange
    rates = {"multa": Decimal("0.01")}
    registry = build_default_registry(
        multa_rates=lambda: InterestRates(rates["multa"]),
    )
    multa = make_debt(DebtType.MULTA, Decimal("100.00"), date(2024, 5, 5))

    # Act
    first = update_debt(multa, REFERENCE_DATE, registry).updated_amount
    rates["multa"] = Decimal("0.02")
    second = update_debt(multa, REFERENCE_DATE, registry).updated_amount

    # Assert
    assert (first, second) == (Decimal("105.00"), Decimal("110.00"))


def test_custom_rates_provider_replaces_the_ipva_defaults() -> None:
    """As taxas e o teto do IPVA podem vir de configuração em vez dos valores padrão."""

    # Arrange
    registry = build_default_registry(
        ipva_rates=lambda: InterestRates(Decimal("0.01"), Decimal("0.5")),
    )
    ipva = make_debt(amount=Decimal("100.00"), due_date=date(2024, 5, 5))

    # Act
    updated = update_debt(ipva, REFERENCE_DATE, registry)

    # Assert
    assert updated.updated_amount == Decimal("105.00")


def test_default_rates_are_the_ones_of_the_business_rules() -> None:
    """Sem configuração, valem 0,33% ao dia com teto de 20% para o IPVA e 1% ao dia para a
    multa."""

    # Arrange
    expected = (Decimal("0.0033"), Decimal("0.20"), Decimal("0.01"))

    # Act
    defaults = (DEFAULT_IPVA_RATE_PER_DAY, DEFAULT_IPVA_CAP_RATIO, DEFAULT_MULTA_RATE_PER_DAY)

    # Assert
    assert defaults == expected


def test_each_strategy_answers_for_its_own_debt_type() -> None:
    """Cada regra de juros atende ao seu próprio tipo de débito."""

    # Arrange
    provider = lambda: InterestRates(Decimal("0.01"))  # noqa: E731

    # Act
    types = (IpvaInterestStrategy(provider).debt_type, MultaInterestStrategy(provider).debt_type)

    # Assert
    assert types == (DebtType.IPVA, DebtType.MULTA)


def test_registry_refuses_a_debt_type_without_a_rule() -> None:
    """Um tipo de débito sem regra de juros cadastrada é recusado com um aviso claro."""

    # Arrange
    empty_registry = InterestStrategyRegistry()

    # Act / Assert
    with pytest.raises(UnsupportedDebtTypeError):
        empty_registry.get(DebtType.IPVA)


def test_registry_refuses_two_rules_for_the_same_debt_type(
    registry: InterestStrategyRegistry,
) -> None:
    """Não é possível cadastrar duas regras de juros para o mesmo tipo de débito."""

    # Arrange
    duplicate = IpvaInterestStrategy(lambda: InterestRates(Decimal("0.01")))

    # Act / Assert
    with pytest.raises(ValueError, match="already registered"):
        registry.register(duplicate)


def test_a_new_debt_type_only_needs_a_new_strategy() -> None:
    """Um novo tipo de débito entra só com uma regra nova, sem alterar as de IPVA e multa."""

    # Arrange
    class FlatInterest(InterestStrategy):
        debt_type = DebtType.MULTA

        def interest(self, original_amount: Decimal, days_overdue: int) -> Decimal:
            return Decimal("10.00")

    registry = InterestStrategyRegistry([FlatInterest()])

    # Act
    updated = update_debt(make_multa(), REFERENCE_DATE, registry)

    # Assert
    assert updated.updated_amount == Decimal("310.50")


@pytest.mark.parametrize(
    ("rate", "cap"),
    [(Decimal("-0.01"), None), (Decimal("0.01"), Decimal("-0.1"))],
)
def test_negative_rates_are_refused(rate: Decimal, cap: Decimal | None) -> None:
    """Uma taxa ou um teto negativo seria um desconto na dívida e por isso é recusado."""

    # Arrange / Act / Assert
    with pytest.raises(ValueError, match="must not be negative"):
        InterestRates(rate, cap)


@pytest.mark.parametrize(
    "amount", [Decimal(0), Decimal("-10.00"), Decimal("NaN"), Decimal("Infinity")]
)
def test_debt_amount_must_be_positive_and_finite(amount: Decimal) -> None:
    """Um débito com valor zero, negativo ou inválido não pode existir."""

    # Arrange / Act / Assert
    with pytest.raises(ValueError, match="positive, finite"):
        Debt(DebtType.IPVA, amount, date(2024, 1, 10), "provider-a", "provider-a")
