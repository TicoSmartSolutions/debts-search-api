"""Consumer of ``debts.search.completed`` (RF-5): thin adapter between the broker and the use case.

It only parses the envelope and delegates. A payload that breaks the contract raises, so the
adapter rejects the message (retries up to the delivery limit, then the DLQ). Idempotency, the
late-result rule and the cache live in ``CompleteSearchFacade``.
"""

from vehicle_debts_common.contracts.events import DebtsSearchCompletedData
from vehicle_debts_common.messaging.ports import Envelope, MessageBus

from app.services.complete_search import CONSUMER_NAME, CompleteSearchFacade


class SearchCompletedConsumer:
    """Handles the results published by the fetchers."""

    def __init__(self, facade: CompleteSearchFacade) -> None:
        """Creates the consumer.

        Args:
            facade: Use case that applies each result.
        """

        self._facade = facade

    async def start(self, bus: MessageBus) -> None:
        """Starts consuming the service queue (the infrastructure creates it)."""

        await bus.subscribe(CONSUMER_NAME, self.handle)

    async def handle(self, envelope: Envelope) -> None:
        """Parses one message and applies it.

        Raises:
            pydantic.ValidationError: If ``data`` does not match the event contract.
            InvalidCompletionError: If the event is inconsistent (rejected to the DLQ).
        """

        data = DebtsSearchCompletedData.model_validate(envelope.data)
        await self._facade.execute(envelope, data)
