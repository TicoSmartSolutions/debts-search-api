"""Tests of the presenter that turns a search view into the public and internal answers."""

from datetime import date
from uuid import uuid4

import pytest
from app.domain.interest import build_default_registry
from app.errors import SearchFailedError
from app.services.presenter import (
    NEW_SEARCH_MESSAGE,
    SEARCH_IN_PROGRESS_MESSAGE,
    SearchPresenter,
)
from app.services.search_view import SearchView
from vehicle_debts_common.clock import SystemClock
from vehicle_debts_common.contracts.enums import SearchStatus

from tests.factories import (
    FAMILY,
    FETCHER,
    IPVA_DAYS_OVERDUE,
    MULTA_DAYS_OVERDUE,
    NOW,
    PLATE,
    PROVIDER_RESPONDED_AT,
    REFERENCE_DATE,
    TOTAL_ORIGINAL,
    TOTAL_UPDATED,
    acceptance_debts,
)

NEXT_DAY = date(2024, 5, 11)


@pytest.fixture
def presenter(clock: SystemClock) -> SearchPresenter:
    """Presenter with the default interest rules, on the business date 2024-05-10."""

    return SearchPresenter(clock, build_default_registry())


def make_view(
    status: SearchStatus = SearchStatus.CONCLUIDA,
    with_debts: bool = True,
    newly_started: bool = False,
) -> SearchView:
    """Builds the view of a search in the given status."""

    completed = status == SearchStatus.CONCLUIDA

    return SearchView(
        protocol_id=uuid4(),
        plate=PLATE,
        status=status,
        provider_responded_at=PROVIDER_RESPONDED_AT if completed else None,
        debts=tuple(acceptance_debts()) if completed and with_debts else (),
        newly_started=newly_started,
    )


def test_completed_search_is_presented_with_interest_and_totals(presenter: SearchPresenter) -> None:
    """A consulta concluída sai completa, com os valores do exemplo da tarefa: 1.800,00 e 555,93 de
    multa."""

    # Arrange
    view = make_view()

    # Act
    answer = presenter.to_public(view)

    # Assert
    assert answer.status_code == 200
    assert answer.body.model_dump(mode="json") == {
        "protocolo": str(view.protocol_id),
        "placa": PLATE,
        "debitos": [
            {
                "tipo": "IPVA",
                "valor_original": 1500.0,
                "valor_atualizado": 1800.0,
                "vencimento": "2024-01-10",
                "dias_atraso": IPVA_DAYS_OVERDUE,
            },
            {
                "tipo": "MULTA",
                "valor_original": 300.5,
                "valor_atualizado": 555.93,
                "vencimento": "2024-02-15",
                "dias_atraso": MULTA_DAYS_OVERDUE,
            },
        ],
        "resumo": {
            "total_original": float(TOTAL_ORIGINAL),
            "total_atualizado": float(TOTAL_UPDATED),
        },
    }


def test_public_answer_does_not_expose_the_provider_or_the_payments(
    presenter: SearchPresenter,
) -> None:
    """A resposta pública não mostra qual provedor achou o débito nem traz os meios de
    pagamento."""

    # Arrange
    view = make_view()

    # Act
    body = presenter.to_public(view).body.model_dump(mode="json")

    # Assert
    assert "pagamentos" not in body
    assert FETCHER not in str(body)
    assert all("fetcher" not in debt for debt in body["debitos"])


def test_plate_without_debts_is_presented_as_a_complete_query_with_zero_totals(
    presenter: SearchPresenter,
) -> None:
    """Uma placa sem débitos sai como consulta completa, sem débitos e com os totais zerados."""

    # Arrange
    view = make_view(with_debts=False)

    # Act
    answer = presenter.to_public(view)

    # Assert
    assert answer.status_code == 200
    body = answer.body.model_dump(mode="json")
    assert body["debitos"] == []
    assert body["resumo"] == {"total_original": 0.0, "total_atualizado": 0.0}


@pytest.mark.parametrize(
    ("newly_started", "message"),
    [(True, NEW_SEARCH_MESSAGE), (False, SEARCH_IN_PROGRESS_MESSAGE)],
)
def test_pending_search_is_presented_with_the_protocol_and_the_matching_message(
    presenter: SearchPresenter, newly_started: bool, message: str
) -> None:
    """Uma consulta em andamento sai com o protocolo e o aviso: o de busca nova só quando esta
    consulta a criou, e o de andamento nos demais casos."""

    # Arrange
    view = make_view(SearchStatus.PENDENTE, newly_started=newly_started)

    # Act
    answer = presenter.to_public(view)

    # Assert
    assert answer.status_code == 202
    assert answer.body.model_dump(mode="json") == {
        "protocolo": str(view.protocol_id),
        "mensagem": message,
    }


def test_failed_search_is_presented_as_an_error_that_carries_the_protocol(
    presenter: SearchPresenter,
) -> None:
    """Uma consulta que falhou vira um aviso de provedores indisponíveis, com o protocolo para
    consulta."""

    # Arrange
    view = make_view(SearchStatus.ERRO)

    # Act / Assert
    with pytest.raises(SearchFailedError) as raised:
        presenter.to_public(view)

    assert raised.value.protocol_id == str(view.protocol_id)


def test_days_overdue_follow_the_business_date_of_the_day() -> None:
    """Um resultado guardado ganha um dia de atraso a cada dia que passa, sem precisar de nova
    busca."""

    # Arrange
    next_day_clock = SystemClock(reference_date=NEXT_DAY, now_provider=lambda: NOW)
    presenter = SearchPresenter(next_day_clock, build_default_registry())

    # Act
    body = presenter.to_public(make_view()).body.model_dump(mode="json")

    # Assert
    assert [debt["dias_atraso"] for debt in body["debitos"]] == [
        IPVA_DAYS_OVERDUE + 1,
        MULTA_DAYS_OVERDUE + 1,
    ]
    assert REFERENCE_DATE < NEXT_DAY


def test_internal_answer_carries_fetcher_family_and_answer_time(
    presenter: SearchPresenter,
) -> None:
    """A resposta interna informa, para cada débito, o provedor e a família, e a hora da
    resposta."""

    # Arrange
    view = make_view()

    # Act
    body = presenter.to_internal(view).model_dump(mode="json")

    # Assert
    assert body["protocolo"] == str(view.protocol_id)
    assert (body["placa"], body["status"]) == (PLATE, "CONCLUIDA")
    assert body["provider_responded_at"] == PROVIDER_RESPONDED_AT.isoformat().replace("+00:00", "Z")
    ipva, multa = body["debts"]
    assert (ipva["fetcher"], ipva["family"]) == (FETCHER, FAMILY)
    assert (ipva["original_amount"], ipva["updated_amount"]) == ("1500.00", "1800.00")
    assert ipva["days_overdue"] == IPVA_DAYS_OVERDUE
    assert (multa["type"], multa["updated_amount"], multa["due_date"]) == (
        "MULTA",
        "555.93",
        "2024-02-15",
    )


@pytest.mark.parametrize("status", [SearchStatus.PENDENTE, SearchStatus.ERRO])
def test_internal_answer_of_an_unfinished_search_has_no_debts(
    presenter: SearchPresenter, status: SearchStatus
) -> None:
    """A resposta interna de uma consulta em andamento ou com erro mostra a situação e nenhum
    débito."""

    # Arrange
    view = make_view(status)

    # Act
    answer = presenter.to_internal(view)

    # Assert
    assert answer.status == status
    assert answer.debts == []
    assert answer.provider_responded_at is None
