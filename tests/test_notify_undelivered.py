"""Tests of the notifier of undelivered results: expiry, grace period, atomic claim and failures."""

import asyncio
from datetime import timedelta

import pytest
from app.cache import CachedSearch, SearchCache
from app.config import DEFAULT_CACHE_TTL_SECONDS, NOTIFICATION_GRACE_SECONDS
from app.container import Services
from app.notifications.channel import (
    FAILURE_MESSAGE,
    LogNotificationChannel,
    SearchNotification,
)
from app.observers import build_event_publisher
from app.repository import SearchRepository
from app.services.notify_undelivered import BATCH_SIZE, UndeliveredNotifier
from sqlalchemy.exc import OperationalError
from vehicle_debts_common.clock import SystemClock
from vehicle_debts_common.config_proxy import ConfigProxy
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.db import SessionFactory

from tests.conftest import MutableNow, SetConfig
from tests.factories import (
    NOW,
    PLATE,
    PROVIDER_RESPONDED_AT,
    SEARCH_DEADLINE_SECONDS,
    acceptance_debts,
)
from tests.helpers import records_named
from tests.store import SearchStore

GRACE = timedelta(seconds=10)
AFTER_GRACE = NOW + GRACE
BEFORE_GRACE = NOW + GRACE - timedelta(seconds=1)
OVERDUE = NOW + timedelta(seconds=SEARCH_DEADLINE_SECONDS + 1)


class RecordingChannel:
    """Channel that remembers what it was asked to send."""

    def __init__(self) -> None:
        """Starts with nothing sent."""

        self.sent: list[SearchNotification] = []

    async def send(self, notification: SearchNotification) -> None:
        """Records the notification."""

        self.sent.append(notification)


class FailingFirstChannel(RecordingChannel):
    """Channel whose first send fails, as an unavailable e-mail service would."""

    def __init__(self) -> None:
        """Starts with the failure armed."""

        super().__init__()
        self._should_fail = True

    async def send(self, notification: SearchNotification) -> None:
        """Fails once, then behaves."""

        if self._should_fail:
            self._should_fail = False
            raise ConnectionError("channel down for jane@example.com")

        await super().send(notification)


@pytest.fixture
def channel() -> RecordingChannel:
    """The channel the notifier under test sends to."""

    return RecordingChannel()


@pytest.fixture
def notifier(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    channel: RecordingChannel,
) -> UndeliveredNotifier:
    """The notifier wired on the test database and a recording channel."""

    return UndeliveredNotifier(session_factory, clock, config, channel, build_event_publisher())


async def test_unread_result_is_notified_once_after_the_grace_period(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Um resultado que ninguém leu em 10 s gera um único aviso, com o protocolo e a placa."""

    # Arrange
    search_id, protocol_id = await store.add_completed_search(completed_at=NOW)
    now_provider.value = AFTER_GRACE

    # Act
    first = await notifier.run_once()
    second = await notifier.run_once()

    # Assert
    assert (first, second) == (1, 0)
    assert channel.sent == [SearchNotification(protocol_id, PLATE, SearchStatus.CONCLUIDA)]
    assert (await store.get_search(search_id)).notified_at == AFTER_GRACE


async def test_result_is_not_notified_before_the_grace_period_ends(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Dentro dos 10 s o cliente ainda pode ler o resultado, então nada é avisado."""

    # Arrange
    await store.add_completed_search(completed_at=NOW)
    now_provider.value = BEFORE_GRACE

    # Act
    sent = await notifier.run_once()

    # Assert
    assert (sent, channel.sent) == (0, [])


async def test_grace_period_follows_the_configuration(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
    set_config: SetConfig,
) -> None:
    """A tolerância vem da configuração: com 30 s, um resultado de 10 s ainda não é avisado."""

    # Arrange
    await store.add_completed_search(completed_at=NOW)
    await set_config(NOTIFICATION_GRACE_SECONDS, 30)
    now_provider.value = AFTER_GRACE

    # Act
    sent = await notifier.run_once()

    # Assert
    assert (sent, channel.sent) == (0, [])


async def test_result_read_by_protocol_within_the_grace_period_is_not_notified(
    services: Services,
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Se o cliente leu o resultado pelo protocolo, ninguém precisa ser avisado."""

    # Arrange
    _, protocol_id = await store.add_completed_search(completed_at=NOW)
    await services.follow_search.execute(str(protocol_id))
    now_provider.value = AFTER_GRACE

    # Act
    sent = await notifier.run_once()

    # Assert
    assert (sent, channel.sent) == (0, [])


async def test_result_delivered_by_the_cache_is_not_notified(
    services: Services,
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
    cache: SearchCache,
) -> None:
    """Se outra consulta da placa recebeu o resultado do cache, a busca não é avisada."""

    # Arrange
    search_id, _ = await store.add_completed_search(completed_at=NOW)
    entry = CachedSearch.from_domain(search_id, PROVIDER_RESPONDED_AT, acceptance_debts())
    await cache.put(PLATE, entry, DEFAULT_CACHE_TTL_SECONDS)
    await services.start_search.execute(PLATE)
    now_provider.value = AFTER_GRACE

    # Act
    sent = await notifier.run_once()

    # Assert
    assert (sent, channel.sent) == (0, [])


async def test_failed_search_is_notified_with_the_failure_message(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Uma busca que terminou em erro e ninguém viu também gera aviso, de falha."""

    # Arrange
    search_id = await store.add_search(status=SearchStatus.ERRO, completed_at=NOW)
    protocol_id = await store.add_protocol(search_id)
    now_provider.value = AFTER_GRACE

    # Act
    await notifier.run_once()

    # Assert
    (notification,) = channel.sent
    assert (notification.protocol_id, notification.status) == (protocol_id, SearchStatus.ERRO)
    assert notification.message == FAILURE_MESSAGE


async def test_two_concurrent_sweeps_notify_a_search_exactly_once(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Com duas réplicas varrendo ao mesmo tempo, a busca é avisada uma vez só."""

    # Arrange
    await store.add_completed_search(completed_at=NOW)
    now_provider.value = AFTER_GRACE
    replicas = [
        UndeliveredNotifier(session_factory, clock, config, channel, build_event_publisher())
        for _ in range(2)
    ]

    # Act
    sent = await asyncio.gather(*(replica.run_once() for replica in replicas))

    # Assert
    assert sum(sent) == 1
    assert len(channel.sent) == 1


async def test_overdue_search_without_reader_becomes_an_error_and_is_notified(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Uma busca vencida que ninguém acompanha vira erro sozinha e, passada a tolerância, é
    avisada."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)
    now_provider.value = OVERDUE

    # Act
    right_after_expiry = await notifier.run_once()
    now_provider.value = OVERDUE + GRACE
    after_grace = await notifier.run_once()

    # Assert
    assert (right_after_expiry, after_grace) == (0, 1)
    assert (await store.get_search(search_id)).status == SearchStatus.ERRO
    assert channel.sent == [SearchNotification(protocol_id, PLATE, SearchStatus.ERRO)]
    assert len(records_named(logs, "status_changed")) == 1


async def test_pending_search_within_the_deadline_is_left_alone(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Uma busca ainda dentro do prazo continua em andamento e não gera aviso."""

    # Arrange
    search_id = await store.add_search()
    await store.add_protocol(search_id)
    now_provider.value = NOW + timedelta(seconds=SEARCH_DEADLINE_SECONDS)

    # Act
    sent = await notifier.run_once()

    # Assert
    assert (sent, channel.sent) == (0, [])
    assert (await store.get_search(search_id)).status == SearchStatus.PENDENTE


async def test_failed_send_releases_the_claim_and_does_not_stop_the_batch(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    store: SearchStore,
    now_provider: MutableNow,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se um envio falha, a reserva volta, o erro é registrado e os demais avisos seguem."""

    # Arrange
    channel = FailingFirstChannel()
    notifier = UndeliveredNotifier(session_factory, clock, config, channel, build_event_publisher())
    first_search, _ = await store.add_completed_search(completed_at=NOW)
    second_search, _ = await store.add_completed_search(completed_at=NOW + timedelta(seconds=1))
    now_provider.value = AFTER_GRACE + timedelta(seconds=1)

    # Act
    first_run = await notifier.run_once()
    second_run = await notifier.run_once()

    # Assert
    assert (first_run, second_run) == (1, 1)
    assert len(channel.sent) == 2
    assert (await store.get_search(first_search)).notified_at is not None
    assert (await store.get_search(second_search)).notified_at is not None
    (failure,) = records_named(logs, "search_notification_failed")
    assert failure.channel_error_type == "ConnectionError"  # type: ignore[attr-defined]
    assert "jane@example.com" not in logs.text


async def test_failed_send_leaves_the_search_unclaimed_for_the_next_sweep(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Depois de um envio que falhou, a busca continua sem reserva para a próxima varredura."""

    # Arrange
    notifier = UndeliveredNotifier(
        session_factory, clock, config, FailingFirstChannel(), build_event_publisher()
    )
    search_id, _ = await store.add_completed_search(completed_at=NOW)
    now_provider.value = AFTER_GRACE

    # Act
    sent = await notifier.run_once()

    # Assert
    assert sent == 0
    assert (await store.get_search(search_id)).notified_at is None


async def test_sweep_handles_at_most_one_batch(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
) -> None:
    """Uma varredura avisa no máximo um lote (100); o resto fica para a seguinte."""

    # Arrange
    for _ in range(BATCH_SIZE + 1):
        await store.add_completed_search(completed_at=NOW)
    now_provider.value = AFTER_GRACE

    # Act
    first = await notifier.run_once()
    second = await notifier.run_once()

    # Assert
    assert (first, second) == (BATCH_SIZE, 1)


async def test_log_channel_notification_never_shows_the_full_plate(
    store: SearchStore,
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    now_provider: MutableNow,
    logs: pytest.LogCaptureFixture,
) -> None:
    """O aviso no log traz protocolo, placa mascarada, situação, canal e mensagem, sem a placa
    inteira."""

    # Arrange
    _, protocol_id = await store.add_completed_search(completed_at=NOW)
    now_provider.value = AFTER_GRACE
    notifier = UndeliveredNotifier(
        session_factory, clock, config, LogNotificationChannel(), build_event_publisher()
    )

    # Act
    await notifier.run_once()

    # Assert
    (record,) = records_named(logs, "search_notification")
    assert record.protocol_id == str(protocol_id)  # type: ignore[attr-defined]
    assert record.status == "CONCLUIDA"  # type: ignore[attr-defined]
    assert record.channel == "log"  # type: ignore[attr-defined]
    assert record.user_message == "Seus débitos estão prontos."  # type: ignore[attr-defined]
    assert record.plate != PLATE  # type: ignore[attr-defined]
    assert PLATE not in logs.text


async def test_loop_survives_a_database_error_and_stops_on_request(
    notifier: UndeliveredNotifier,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Um erro de banco numa varredura é registrado, o laço segue e para quando pedido."""

    # Arrange
    stop_event = asyncio.Event()
    calls: list[int] = []

    async def flaky_run_once() -> int:
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("SELECT 1", {}, ConnectionError("database down"))
        stop_event.set()
        return 0

    monkeypatch.setattr(notifier, "run_once", flaky_run_once)
    monkeypatch.setattr(notifier, "_interval_seconds", 0.01)

    # Act
    await asyncio.wait_for(notifier.run(stop_event), timeout=5)

    # Assert
    assert len(calls) == 2
    assert len(records_named(logs, "notification_sweep_failed")) == 1


async def test_loop_survives_an_error_that_is_not_from_sqlalchemy(
    notifier: UndeliveredNotifier,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Um OSError (ex.: banco recusando conexão) não encerra o laço: a próxima varredura roda."""

    # Arrange
    stop_event = asyncio.Event()
    calls: list[int] = []

    async def flaky_run_once() -> int:
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionRefusedError("connection refused by 10.0.0.1")
        stop_event.set()
        return 0

    monkeypatch.setattr(notifier, "run_once", flaky_run_once)
    monkeypatch.setattr(notifier, "_interval_seconds", 0.01)

    # Act
    await asyncio.wait_for(notifier.run(stop_event), timeout=5)

    # Assert
    assert len(calls) == 2
    failures = records_named(logs, "notification_sweep_failed")
    assert [record.error_type for record in failures] == ["ConnectionRefusedError"]  # type: ignore[attr-defined]
    assert "10.0.0.1" not in logs.text


@pytest.mark.parametrize("interval", [0, -1])
def test_notifier_refuses_a_non_positive_interval(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    channel: RecordingChannel,
    interval: float,
) -> None:
    """O intervalo entre varreduras precisa ser positivo."""

    # Act / Assert
    with pytest.raises(ValueError, match="interval_seconds"):
        UndeliveredNotifier(
            session_factory,
            clock,
            config,
            channel,
            build_event_publisher(),
            interval_seconds=interval,
        )


async def test_search_without_protocol_is_skipped_and_leaves_the_sweep(
    notifier: UndeliveredNotifier,
    channel: RecordingChannel,
    store: SearchStore,
    now_provider: MutableNow,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Uma busca sem protocolo (situação que não deveria existir) não é avisada nem volta a
    ocupar o lote."""

    # Arrange
    search_id = await store.add_search(status=SearchStatus.ERRO, completed_at=NOW)
    now_provider.value = AFTER_GRACE

    # Act
    first = await notifier.run_once()
    second = await notifier.run_once()

    # Assert
    assert (first, second, channel.sent) == (0, 0, [])
    assert len(records_named(logs, "search_without_protocol")) == 1
    assert (await store.get_search(search_id)).notified_at is not None


async def test_claim_that_cannot_be_released_is_reported(
    session_factory: SessionFactory,
    clock: SystemClock,
    config: ConfigProxy,
    store: SearchStore,
    now_provider: MutableNow,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se o envio falha e o banco também não deixa devolver a reserva, o erro é registrado e o
    lote segue."""

    # Arrange
    async def release_fails(*_args: object, **_kwargs: object) -> bool:
        raise OperationalError("UPDATE", {}, ConnectionError("database down"))

    monkeypatch.setattr(SearchRepository, "release_notification", release_fails)
    notifier = UndeliveredNotifier(
        session_factory, clock, config, FailingFirstChannel(), build_event_publisher()
    )
    await store.add_completed_search(completed_at=NOW)
    now_provider.value = AFTER_GRACE

    # Act
    sent = await notifier.run_once()

    # Assert
    assert sent == 0
    assert len(records_named(logs, "notification_claim_not_released")) == 1


async def test_overdue_search_finished_by_someone_else_is_not_announced(
    notifier: UndeliveredNotifier,
    store: SearchStore,
    now_provider: MutableNow,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Se outra réplica já encerrou a busca vencida, esta varredura não anuncia a mudança."""

    # Arrange
    async def already_expired(*_args: object, **_kwargs: object) -> bool:
        return False

    monkeypatch.setattr("app.services.notify_undelivered.expire_if_overdue", already_expired)
    search_id = await store.add_search()
    await store.add_protocol(search_id)
    now_provider.value = OVERDUE

    # Act
    await notifier.run_once()

    # Assert
    assert records_named(logs, "status_changed") == []
