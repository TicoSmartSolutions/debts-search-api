"""Use case "entregar à payments-api": the internal view of a search (RF-6).

The ``payments-api`` reads it to simulate, validate the order (30 minutes from the provider answer)
and ask the bill from the same fetcher family. It is never routed by the ``api-gateway``
(RNF-1) and never waits: it reports the status as it is.
"""

from app.errors import ProtocolNotFoundError
from app.services.follow_search import parse_protocol_id
from app.services.search_view import SearchReader, SearchView


class DeliverSearchFacade:
    """Returns the search of a protocol for internal consumers."""

    def __init__(self, reader: SearchReader) -> None:
        """Creates the use case.

        Args:
            reader: Loads the view (applies the deadline rule).
        """

        self._reader = reader

    async def execute(self, raw_protocol_id: str) -> SearchView:
        """Returns the view of the protocol, whatever its status.

        Raises:
            ProtocolNotFoundError: If the protocol does not exist.
        """

        view = await self._reader.load(parse_protocol_id(raw_protocol_id))
        if view is None:
            raise ProtocolNotFoundError

        return view
