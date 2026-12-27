"""Composition root: builds the use cases and the background components from the shared resources.

Every collaborator is injected, so each piece can be replaced by a fake. Nothing here opens a
connection; ``app.main`` owns the lifecycle of the resources it passes in.
"""

from dataclasses import dataclass

from vehicle_debts_common.clock import Clock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.db import SessionFactory
from vehicle_debts_common.inbox import Inbox
from vehicle_debts_common.messaging.factory import MessageBroker
from vehicle_debts_common.outbox import OutboxPublisher, OutboxWriter

from app.cache import SearchCache
from app.config import ipva_rates_provider, multa_rates_provider
from app.consumer import SearchCompletedConsumer
from app.domain.interest import build_default_registry
from app.models import OUTBOX_TABLE, PROCESSED_EVENTS_TABLE
from app.notifications.channel import LogNotificationChannel
from app.observers import build_event_publisher
from app.services.complete_search import CompleteSearchFacade
from app.services.deliver_search import DeliverSearchFacade
from app.services.delivery import DeliveryRecorder
from app.services.follow_search import FollowSearchFacade
from app.services.notify_undelivered import UndeliveredNotifier
from app.services.presenter import SearchPresenter
from app.services.search_view import SearchReader
from app.services.start_search import StartSearchFacade

OUTBOX_POLL_INTERVAL_SECONDS = 0.25
"""Short on purpose: the client already holds the protocol while the request event is published."""


@dataclass(frozen=True, slots=True)
class Services:
    """What the routes and the background tasks use."""

    start_search: StartSearchFacade
    follow_search: FollowSearchFacade
    deliver_search: DeliverSearchFacade
    presenter: SearchPresenter
    consumer: SearchCompletedConsumer
    outbox_publisher: OutboxPublisher
    undelivered_notifier: UndeliveredNotifier


def build_services(
    *,
    session_factory: SessionFactory,
    clock: Clock,
    config: ConfigProxy,
    cache: SearchCache,
    broker: MessageBroker,
) -> Services:
    """Wires the use cases (Facades), the consumer and the background tasks.

    The notification channel is chosen here: a new channel (e-mail, push) replaces
    ``LogNotificationChannel`` and the notifier does not change.
    """

    publisher = build_event_publisher()
    registry = build_default_registry(ipva_rates_provider(config), multa_rates_provider(config))
    reader = SearchReader(session_factory, clock, config, publisher)

    return Services(
        start_search=StartSearchFacade(
            session_factory,
            clock,
            config,
            cache,
            OutboxWriter(OUTBOX_TABLE, clock),
            publisher,
        ),
        follow_search=FollowSearchFacade(
            reader, clock, publisher, DeliveryRecorder(session_factory, clock)
        ),
        deliver_search=DeliverSearchFacade(reader),
        presenter=SearchPresenter(clock, registry),
        consumer=SearchCompletedConsumer(
            CompleteSearchFacade(
                session_factory,
                Inbox(PROCESSED_EVENTS_TABLE, clock),
                clock,
                config,
                cache,
                publisher,
            )
        ),
        outbox_publisher=OutboxPublisher(
            session_factory,
            OUTBOX_TABLE,
            broker,
            clock,
            scheduler=broker,
            poll_interval_seconds=OUTBOX_POLL_INTERVAL_SECONDS,
        ),
        undelivered_notifier=UndeliveredNotifier(
            session_factory, clock, config, LogNotificationChannel(), publisher
        ),
    )
