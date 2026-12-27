"""Channel that tells the user a search finished and nobody received its result (RN-5, RN-7).

``NotificationChannel`` is a port (Adapter pattern): the notifier depends only on it, so e-mail or
push are new classes injected in ``app.container``, with no change to the notifier (RNF-4). Today
the only channel is a log record, with the plate always masked (RNF-3).
"""

import logging
from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.plate import mask_plate

logger = logging.getLogger(__name__)

LOG_CHANNEL_NAME: Final = "log"
SUCCESS_MESSAGE: Final = "Seus débitos estão prontos."
FAILURE_MESSAGE: Final = "Não foi possível consultar seus débitos. Tente novamente."


@dataclass(frozen=True, slots=True)
class SearchNotification:
    """What the user must be told about a finished search.

    Attributes:
        protocol_id: First protocol of the search (the one the user received).
        plate: Normalized plate (channels must mask or avoid showing it).
        status: Final status of the search (``CONCLUIDA`` or ``ERRO``).
    """

    protocol_id: UUID
    plate: str
    status: SearchStatus

    @property
    def message(self) -> str:
        """Text for the user: success for ``CONCLUIDA``, failure for any other final status."""

        return SUCCESS_MESSAGE if self.status == SearchStatus.CONCLUIDA else FAILURE_MESSAGE


class NotificationChannel(Protocol):
    """Port of a way to notify the user (log, e-mail, push)."""

    async def send(self, notification: SearchNotification) -> None:
        """Delivers the notification; raises when it could not be sent (the caller retries)."""
        ...


class LogNotificationChannel:
    """Channel that only writes the notification to the log (nothing is collected yet, RN-7)."""

    async def send(self, notification: SearchNotification) -> None:
        """Logs ``search_notification`` with the protocol, the masked plate and the message."""

        logger.info(
            "search_notification",
            extra={
                "protocol_id": str(notification.protocol_id),
                "plate": mask_plate(notification.plate),
                "status": notification.status.value,
                "channel": LOG_CHANNEL_NAME,
                "user_message": notification.message,
            },
        )
