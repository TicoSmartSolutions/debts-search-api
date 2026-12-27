"""Journey of a protocol for work that is not an answer to that protocol's own request.

A user journey has one ``trace_id`` (the one of the request that created the protocol, stored in
``search.protocols.trace_id``) and the ``protocol_id`` of the end user. The request or message
that reads a protocol joins its journey with ``join_journey`` directly. Work done on behalf of
*other* protocols (the notifier sweep, the expiry of a stale search met by a new query) uses
``journey_scope``: the block runs inside that journey and the surrounding trace is restored
afterwards. Joining never raises (a missing or invalid value is ignored by the library).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID

from vehicle_debts_common.tracing import (
    DEFAULT_TRACE_FLAGS,
    SUPPORTED_VERSION,
    TraceContext,
    continue_trace,
    current_trace_context,
    join_journey,
    use_trace_context,
)

from app.models import ProtocolRecord

_PLACEHOLDER_SPAN_ID = "0" * 15 + "1"  # Any valid span id: ``continue_trace`` replaces it.


@dataclass(frozen=True, slots=True)
class Journey:
    """The journey stored in a protocol; both parts are ``None`` for an unknown protocol."""

    trace_id: str | None = None
    protocol_id: UUID | None = None

    @classmethod
    def of(cls, protocol: ProtocolRecord | None) -> "Journey":
        """Reads the journey of a protocol (``None`` gives an empty journey)."""

        if protocol is None:
            return cls()

        return cls(trace_id=protocol.trace_id, protocol_id=protocol.id)


@contextmanager
def journey_scope(journey: Journey) -> Iterator[None]:
    """Runs a block inside the journey, isolated from the surrounding request or job.

    The previous ``trace_id`` of the surrounding work (when there is one) stays in the logs as
    ``request_trace_id``. A background job has none, so the block starts already in the journey
    trace (a new span of it): no ``request_trace_id`` that no other log line carries. Without a
    valid journey ``trace_id`` it starts a fresh trace.
    """

    with use_trace_context(current_trace_context() or _opening_context(journey)):
        join_journey(journey.trace_id, journey.protocol_id)
        yield


def _opening_context(journey: Journey) -> TraceContext:
    """Returns a new span of the journey trace, or a fresh trace when it has no valid one."""

    # ``continue_trace`` validates the ``trace_id`` and picks a new span id, so the placeholder
    # span below never reaches a log line or a header.
    return continue_trace(
        f"{SUPPORTED_VERSION}-{journey.trace_id}-{_PLACEHOLDER_SPAN_ID}-{DEFAULT_TRACE_FLAGS}"
        if journey.trace_id
        else None
    )
