"""Tests of the status of a search (State as a transition matrix) and its deadline."""

from datetime import timedelta

import pytest
from app.domain.search_status import (
    InvalidSearchTransitionError,
    can_transition,
    ensure_transition,
    has_exceeded_deadline,
    is_final,
)
from vehicle_debts_common.contracts.enums import SearchStatus

from tests.factories import NOW, SEARCH_DEADLINE_SECONDS

ALLOWED_TRANSITIONS = [
    (SearchStatus.PENDENTE, SearchStatus.CONCLUIDA),
    (SearchStatus.PENDENTE, SearchStatus.ERRO),
]
FORBIDDEN_TRANSITIONS = [
    (SearchStatus.PENDENTE, SearchStatus.PENDENTE),
    (SearchStatus.CONCLUIDA, SearchStatus.PENDENTE),
    (SearchStatus.CONCLUIDA, SearchStatus.CONCLUIDA),
    (SearchStatus.CONCLUIDA, SearchStatus.ERRO),
    (SearchStatus.ERRO, SearchStatus.PENDENTE),
    (SearchStatus.ERRO, SearchStatus.CONCLUIDA),
    (SearchStatus.ERRO, SearchStatus.ERRO),
]


@pytest.mark.parametrize(("current", "target"), ALLOWED_TRANSITIONS)
def test_pending_search_can_finish_with_success_or_error(
    current: SearchStatus, target: SearchStatus
) -> None:
    """Uma busca em andamento pode terminar com sucesso ou com erro."""

    # Arrange / Act
    allowed = can_transition(current, target)

    # Assert
    assert allowed is True
    ensure_transition(current, target)


@pytest.mark.parametrize(("current", "target"), FORBIDDEN_TRANSITIONS)
def test_finished_search_accepts_no_other_status(
    current: SearchStatus, target: SearchStatus
) -> None:
    """Uma busca que já terminou não muda mais de situação."""

    # Arrange / Act
    allowed = can_transition(current, target)

    # Assert
    assert allowed is False
    with pytest.raises(InvalidSearchTransitionError):
        ensure_transition(current, target)


@pytest.mark.parametrize(
    ("status", "final"),
    [
        (SearchStatus.PENDENTE, False),
        (SearchStatus.CONCLUIDA, True),
        (SearchStatus.ERRO, True),
    ],
)
def test_only_success_and_error_are_final(status: SearchStatus, final: bool) -> None:
    """Só a busca concluída ou com erro é considerada terminada."""

    # Arrange / Act
    result = is_final(status)

    # Assert
    assert result is final


@pytest.mark.parametrize(
    ("age_seconds", "exceeded"),
    [
        (0, False),
        (SEARCH_DEADLINE_SECONDS - 1, False),
        (SEARCH_DEADLINE_SECONDS, False),
        (SEARCH_DEADLINE_SECONDS + 1, True),
    ],
)
def test_search_only_exceeds_the_deadline_after_the_limit(age_seconds: int, exceeded: bool) -> None:
    """A busca só vence depois de passar do prazo; no último segundo do prazo ainda vale."""

    # Arrange
    started_at = NOW - timedelta(seconds=age_seconds)

    # Act
    result = has_exceeded_deadline(started_at, NOW, SEARCH_DEADLINE_SECONDS)

    # Assert
    assert result is exceeded
