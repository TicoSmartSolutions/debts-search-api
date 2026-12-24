"""Tests of the summary (totals) of a response."""

from decimal import Decimal

from app.domain.interest import build_default_registry, update_debts
from app.domain.summary import summarize

from tests.factories import (
    REFERENCE_DATE,
    TOTAL_ORIGINAL,
    TOTAL_UPDATED,
    acceptance_debts,
    make_debt,
)


def test_summary_of_the_acceptance_debts_has_the_expected_totals() -> None:
    """O resumo de um IPVA e uma multa soma 1800,50 de valor original e 2355,93 de valor
    atualizado."""

    # Arrange
    updated = update_debts(acceptance_debts(), REFERENCE_DATE, build_default_registry())

    # Act
    summary = summarize(updated)

    # Assert
    assert summary.total_original == TOTAL_ORIGINAL
    assert summary.total_updated == TOTAL_UPDATED


def test_summary_of_a_plate_without_debts_is_zero() -> None:
    """Uma placa sem débitos tem os dois totais zerados."""

    # Arrange
    updated = update_debts([], REFERENCE_DATE, build_default_registry())

    # Act
    summary = summarize(updated)

    # Assert
    assert summary.total_original == Decimal("0.00")
    assert summary.total_updated == Decimal("0.00")
    assert str(summary.total_updated) == "0.00"


def test_summary_totals_keep_two_decimal_places() -> None:
    """Os totais sempre saem com duas casas decimais."""

    # Arrange
    updated = update_debts(
        [make_debt(amount=Decimal("10.5"))], REFERENCE_DATE, build_default_registry()
    )

    # Act
    summary = summarize(iter(updated))

    # Assert
    assert str(summary.total_original) == "10.50"
