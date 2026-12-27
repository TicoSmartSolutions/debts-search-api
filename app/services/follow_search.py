"""Use case "acompanhar": follows a query by its protocol (RF-2).

Answers with the current view, without waiting: the client polls (every 2 s in the frontend)
until the search is final. A pending search past its deadline is finished as ``ERRO`` by the
reader (or by the notifier sweep), so the client never polls forever.

A final view (``CONCLUIDA`` or ``ERRO``) is a delivery of the result: the search is marked as
delivered, so the notifier does not announce it (RN-6).
"""

from uuid import UUID

from vehicle_debts_common.clock import Clock
from vehicle_debts_common.events_bus import DomainEventPublisher

from app.domain.search_status import is_final
from app.errors import ProtocolNotFoundError
from app.observers import AnswerOrigin
from app.services.delivery import DeliveryRecorder
from app.services.search_view import SearchReader, SearchView, announce_answered


def parse_protocol_id(raw_protocol_id: str) -> UUID:
    """Parses a protocol received in a URL.

    Raises:
        ProtocolNotFoundError: If it is not a UUID (it cannot exist, so it is a 404, not a 400).
    """

    try:
        return UUID(raw_protocol_id)
    except ValueError as error:
        raise ProtocolNotFoundError from error


class FollowSearchFacade:
    """Returns the current view of a protocol."""

    def __init__(
        self,
        reader: SearchReader,
        clock: Clock,
        publisher: DomainEventPublisher,
        delivery: DeliveryRecorder,
    ) -> None:
        """Creates the use case.

        Args:
            reader: Loads the view (applies the deadline rule).
            clock: Real clock, for the event instant.
            publisher: Receives the outcome of the follow-up (logs).
            delivery: Records that a final result reached the client.
        """

        self._reader = reader
        self._clock = clock
        self._publisher = publisher
        self._delivery = delivery

    async def execute(self, raw_protocol_id: str) -> SearchView:
        """Returns the view of the protocol, marking the search as delivered if it is final.

        Raises:
            ProtocolNotFoundError: If the protocol does not exist.
        """

        view = await self._reader.load(parse_protocol_id(raw_protocol_id))
        if view is None:
            raise ProtocolNotFoundError

        if is_final(view.status):
            await self._delivery.mark_delivered(view.protocol_id)

        announce_answered(self._publisher, view, AnswerOrigin.FOLLOW_UP, self._clock.now())

        return view
