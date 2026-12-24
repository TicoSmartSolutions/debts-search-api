"""Long polling of a search (RF-3): waits a few seconds for the result before giving up.

It polls the database at short intervals through ``SearchReader``, each poll in its own short
transaction, so no connection or transaction is held while waiting. The wait never exceeds the
configured ``search.long_poll_seconds`` (5 s by default), keeping the total answer time below the
timeout of the callers (the ``api-gateway`` allows about 10 s).
"""

import asyncio
from typing import Final
from uuid import UUID

from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchStatus

from app.config import LONG_POLL_SECONDS
from app.services.search_view import SearchReader, SearchView

POLL_INTERVAL_SECONDS: Final = 0.25


class LongPoller:
    """Waits for a pending search to finish, up to the configured time."""

    def __init__(
        self,
        reader: SearchReader,
        config: ConfigProxy,
        poll_interval_seconds: float = POLL_INTERVAL_SECONDS,
    ) -> None:
        """Creates the poller.

        Args:
            reader: Loads the current view of a protocol.
            config: In-memory configuration (long polling time).
            poll_interval_seconds: Pause between database reads; must be positive.

        Raises:
            ValueError: If the interval is not positive.
        """

        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be positive.")

        self._reader = reader
        self._config = config
        self._poll_interval_seconds = poll_interval_seconds

    async def wait(self, protocol_id: UUID) -> SearchView | None:
        """Returns the view as soon as it is final, or the pending view when the time is over.

        Returns:
            The last view read, or ``None`` if the protocol disappeared (should not happen).
        """

        loop = asyncio.get_running_loop()
        give_up_at = loop.time() + self._config.get(LONG_POLL_SECONDS)

        while True:
            view = await self._reader.load(protocol_id)
            if view is None or view.status != SearchStatus.PENDENTE:
                return view

            remaining = give_up_at - loop.time()
            if remaining <= 0:
                return view

            await asyncio.sleep(min(self._poll_interval_seconds, remaining))
