"""Status of a search (section 9.4): ``PENDENTE`` becomes ``CONCLUIDA`` or ``ERRO``.

State pattern as a transition matrix: a table of allowed moves instead of one class per state.
Both final states accept no further transition, which is what makes a late result for a search
already in ``ERRO`` (or a duplicated one) detectable and ignorable.
"""

from collections.abc import Mapping
from datetime import datetime, timedelta
from types import MappingProxyType

from vehicle_debts_common.contracts.enums import SearchStatus

_ALLOWED_TRANSITIONS: Mapping[SearchStatus, frozenset[SearchStatus]] = MappingProxyType(
    {
        SearchStatus.PENDENTE: frozenset({SearchStatus.CONCLUIDA, SearchStatus.ERRO}),
        SearchStatus.CONCLUIDA: frozenset(),
        SearchStatus.ERRO: frozenset(),
    }
)


class InvalidSearchTransitionError(ValueError):
    """Raised when a status change is not allowed by the transition matrix."""


def can_transition(current: SearchStatus, target: SearchStatus) -> bool:
    """Tells whether the search may move from ``current`` to ``target``."""

    return target in _ALLOWED_TRANSITIONS[current]


def ensure_transition(current: SearchStatus, target: SearchStatus) -> None:
    """Raises ``InvalidSearchTransitionError`` unless the move is allowed."""

    if not can_transition(current, target):
        raise InvalidSearchTransitionError(f"Search cannot move from {current} to {target}.")


def is_final(status: SearchStatus) -> bool:
    """Tells whether the status accepts no further transition."""

    return not _ALLOWED_TRANSITIONS[status]


def has_exceeded_deadline(started_at: datetime, now: datetime, deadline_seconds: int) -> bool:
    """Tells whether a pending search is older than its deadline (it becomes ``ERRO`` on read).

    Args:
        started_at: When the search was created (timezone-aware).
        now: Current real instant (timezone-aware).
        deadline_seconds: Search deadline (30 s by default, section 9.5).
    """

    return now - started_at > timedelta(seconds=deadline_seconds)
