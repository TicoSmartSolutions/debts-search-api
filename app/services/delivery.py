"""Delivery of a final result: records that a client received it (RN-6).

A delivery is the follow-up by protocol that returns a final view (``CONCLUIDA`` or ``ERRO``) or an
answer from the cache. It is what keeps the notifier from announcing a result the user already
has. The internal route used by the ``payments-api`` is not a delivery to the user and never marks.
"""

import logging
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from vehicle_debts_common.clock import Clock
from vehicle_debts_common.db import SessionFactory, session_scope

from app.repository import SearchRepository

logger = logging.getLogger(__name__)


class DeliveryRecorder:
    """Marks the search of a protocol as delivered, in its own short transaction."""

    def __init__(self, session_factory: SessionFactory, clock: Clock) -> None:
        """Creates the recorder.

        Args:
            session_factory: Factory of database sessions.
            clock: Real clock (the delivery instant).
        """

        self._session_factory = session_factory
        self._clock = clock

    async def mark_delivered(self, protocol_id: UUID) -> None:
        """Records that the final result of the protocol's search reached a client.

        Best effort: the client already holds the result, so a database failure is logged and
        swallowed. The worst consequence is one redundant notification.
        """

        try:
            async with session_scope(self._session_factory) as session:
                await SearchRepository(session).mark_delivered_by_protocol(
                    protocol_id, self._clock.now()
                )
        except SQLAlchemyError as error:
            logger.warning(
                "delivery_not_recorded",
                extra={"protocol_id": str(protocol_id), "error_type": type(error).__name__},
            )
