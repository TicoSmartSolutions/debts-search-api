"""Notifier of undelivered results (RF-7, RF-8): a periodic sweep over finished searches.

Facade over the repository, the clock, the configuration and the notification channel. Each
``run_once``:

1. finishes as ``ERRO`` the ``PENDENTE`` searches past their deadline, so a search that nobody
   follows does not depend on a read to end (RN-3, RF-8);
2. lists, in a bounded batch and through a partial index, the finished searches whose result was
   neither delivered to anyone (by protocol or cache, RN-6) nor notified yet, and that finished at
   least ``notification.grace_seconds`` ago (RN-5);
3. claims each one with an atomic ``UPDATE`` and only then sends, so with several replicas each
   search is notified at most once (RNF-5). If the send fails the claim is released and a later
   sweep tries again.

Nothing here knows how the user is notified: that is the ``NotificationChannel`` (RNF-4).
"""

import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from vehicle_debts_common.clock import Clock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.db import SessionFactory, session_scope
from vehicle_debts_common.events_bus import DomainEventPublisher

from app.config import NOTIFICATION_GRACE_SECONDS, SEARCH_DEADLINE_SECONDS
from app.models import SearchRecord
from app.notifications.channel import NotificationChannel, SearchNotification
from app.repository import SearchRepository
from app.services.expiry import ExpiredSearch, announce_expired_in_journey, expire_with_journey
from app.services.journey import Journey, journey_scope

NOTIFY_INTERVAL_SECONDS: Final = 2.0
BATCH_SIZE: Final = 100  # Upper bound of searches handled per step, so a sweep stays cheap.

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Claim:
    """A reserved notification and the journey it is logged under."""

    notification: SearchNotification
    journey: Journey


class UndeliveredNotifier:
    """Expires overdue searches and notifies the finished ones nobody received."""

    def __init__(
        self,
        session_factory: SessionFactory,
        clock: Clock,
        config: ConfigProxy,
        channel: NotificationChannel,
        publisher: DomainEventPublisher,
        interval_seconds: float = NOTIFY_INTERVAL_SECONDS,
    ) -> None:
        """Creates the notifier (every collaborator is replaceable by a fake).

        Args:
            session_factory: Factory of database sessions.
            clock: Real clock (deadline and grace period use ``now()``, never the business date).
            config: In-memory configuration (search deadline and notification grace).
            channel: How the user is notified.
            publisher: Receives the status change of the searches expired here (logs).
            interval_seconds: Pause between sweeps in ``run``.

        Raises:
            ValueError: If the interval is not positive.
        """

        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive.")

        self._session_factory = session_factory
        self._clock = clock
        self._config = config
        self._channel = channel
        self._publisher = publisher
        self._interval_seconds = interval_seconds

    async def run(self, stop_event: asyncio.Event) -> None:
        """Sweeps periodically until ``stop_event`` is set; a failed sweep is only skipped."""

        while not stop_event.is_set():
            await self._run_once_safely()
            with suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval_seconds)

    async def run_once(self) -> int:
        """Runs one sweep.

        Returns:
            How many notifications were sent.

        Raises:
            Exception: If the database fails while expiring or listing. The driver may raise
                errors that are not ``SQLAlchemyError`` (e.g. ``ConnectionRefusedError``).
        """

        await self._expire_overdue_searches()

        return await self._notify_undelivered_searches()

    async def _run_once_safely(self) -> None:
        """Runs one sweep, logging (not raising) any failure so the loop goes on.

        ``CancelledError`` is a ``BaseException``, so shutdown still propagates.
        """

        try:
            await self.run_once()
        except Exception as error:  # Driver errors are not always SQLAlchemyError.
            logger.warning("notification_sweep_failed", extra={"error_type": type(error).__name__})

    async def _expire_overdue_searches(self) -> None:
        """Finishes the pending searches past their deadline as ``ERRO`` and announces them."""

        now = self._clock.now()
        deadline = self._config.get(SEARCH_DEADLINE_SECONDS)
        expired_searches: list[ExpiredSearch] = []

        async with session_scope(self._session_factory) as session:
            repository = SearchRepository(session)
            overdue = await repository.list_overdue_pending_searches(
                now - timedelta(seconds=deadline), BATCH_SIZE
            )
            for search in overdue:
                expired = await expire_with_journey(repository, search, now, deadline)
                if expired is not None:
                    expired_searches.append(expired)

        for expired in expired_searches:
            announce_expired_in_journey(self._publisher, expired, now)

    async def _notify_undelivered_searches(self) -> int:
        """Notifies the finished searches that were neither delivered nor notified."""

        finished_before = self._clock.now() - timedelta(
            seconds=self._config.get(NOTIFICATION_GRACE_SECONDS)
        )
        async with session_scope(self._session_factory) as session:
            candidates = await SearchRepository(session).list_undelivered_finished_searches(
                finished_before, BATCH_SIZE
            )

        sent = 0
        for search in candidates:
            if await self._notify(search):
                sent += 1

        return sent

    async def _notify(self, search: SearchRecord) -> bool:
        """Claims one search and sends its notification; a failure never reaches the batch.

        Returns:
            ``True`` if the notification was sent.
        """

        claimed_at = self._clock.now()
        claim = await self._claim(search, claimed_at)
        if claim is None:
            return False

        # Each notification is logged under the journey of its protocol, not under the sweep.
        with journey_scope(claim.journey):
            return await self._send(claim.notification, search.id, claimed_at)

    async def _send(
        self, notification: SearchNotification, search_id: UUID, claimed_at: datetime
    ) -> bool:
        """Sends the notification; on failure gives the claim back so a later sweep retries."""

        try:
            await self._channel.send(notification)
        except Exception as error:  # Channels are pluggable: any failure must only skip this item.
            logger.error(
                "search_notification_failed",
                extra={
                    "protocol_id": str(notification.protocol_id),
                    "channel_error_type": type(error).__name__,
                },
            )
            await self._release(search_id, claimed_at)
            return False

        return True

    async def _claim(self, search: SearchRecord, claimed_at: datetime) -> "_Claim | None":
        """Reserves the notification (committed before sending) and builds it.

        Returns:
            The notification with its journey, or ``None`` when another replica claimed the
            search or a client received the result in the meantime.
        """

        async with session_scope(self._session_factory) as session:
            repository = SearchRepository(session)
            if not await repository.claim_notification(search.id, claimed_at):
                return None

            protocol = await repository.find_first_protocol(search.id)

        if protocol is None:
            # A search is created with its first protocol, so this should not happen. The claim
            # is kept: the search leaves the sweep instead of being retried forever.
            logger.warning("search_without_protocol", extra={"search_id": str(search.id)})
            return None

        return _Claim(
            notification=SearchNotification(protocol.id, search.plate, search.status),
            journey=Journey.of(protocol),
        )

    async def _release(self, search_id: UUID, claimed_at: datetime) -> None:
        """Gives the claim back so a later sweep retries; a database failure is only logged."""

        try:
            async with session_scope(self._session_factory) as session:
                await SearchRepository(session).release_notification(search_id, claimed_at)
        except SQLAlchemyError as error:
            logger.error(
                "notification_claim_not_released",
                extra={"search_id": str(search_id), "error_type": type(error).__name__},
            )
