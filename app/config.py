"""Service settings (environment) and the configuration keys stored in PostgreSQL (RN-10).

Environment values are read once on startup. The keys below live in the ``app_config`` table of
the ``search`` schema; each one has a code default (section 9.5), so the service works with an
empty table and ``ensure_config_defaults`` seeds whatever is missing.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from vehicle_debts_common.config_proxy import (
    ConfigKey,
    ConfigProxy,
    decimal_key,
    int_key,
)

from app.domain.interest import (
    DEFAULT_IPVA_CAP_RATIO,
    DEFAULT_IPVA_RATE_PER_DAY,
    DEFAULT_MULTA_RATE_PER_DAY,
    InterestRates,
    RatesProvider,
)

SERVICE_NAME = "debts-search-api"

DEFAULT_CACHE_TTL_SECONDS = 1500
DEFAULT_SEARCH_DEADLINE_SECONDS = 300
DEFAULT_NOTIFICATION_GRACE_SECONDS = 10
_MAX_RATE = Decimal(1)

IPVA_RATE_PER_DAY = decimal_key(
    "interest.ipva.rate_per_day", DEFAULT_IPVA_RATE_PER_DAY, Decimal(0), _MAX_RATE
)
IPVA_CAP_RATIO = decimal_key(
    "interest.ipva.cap_ratio", DEFAULT_IPVA_CAP_RATIO, Decimal(0), _MAX_RATE
)
MULTA_RATE_PER_DAY = decimal_key(
    "interest.multa.rate_per_day", DEFAULT_MULTA_RATE_PER_DAY, Decimal(0), _MAX_RATE
)
CACHE_TTL_SECONDS = int_key("cache.ttl_seconds", DEFAULT_CACHE_TTL_SECONDS, minimum=1)
SEARCH_DEADLINE_SECONDS = int_key(
    "search.deadline_seconds", DEFAULT_SEARCH_DEADLINE_SECONDS, minimum=1
)
NOTIFICATION_GRACE_SECONDS = int_key(
    "notification.grace_seconds", DEFAULT_NOTIFICATION_GRACE_SECONDS, minimum=0
)

CONFIG_KEYS: tuple[ConfigKey, ...] = (
    IPVA_RATE_PER_DAY,
    IPVA_CAP_RATIO,
    MULTA_RATE_PER_DAY,
    CACHE_TTL_SECONDS,
    SEARCH_DEADLINE_SECONDS,
    NOTIFICATION_GRACE_SECONDS,
)
"""Every key the service reads; ``ConfigProxy`` rejects a key that is not listed here."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Environment settings of the service.

    ``MESSAGE_BROKER``, ``RABBITMQ_URL`` and ``REFERENCE_DATE`` are read by the shared library
    (``build_message_broker`` and ``build_clock``), so they are not repeated here.
    """

    database_url: str
    redis_url: str | None = None

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        """Reads the settings from the environment.

        Raises:
            ValueError: If ``DATABASE_URL`` is missing or blank.
        """

        source = os.environ if environ is None else environ
        database_url = source.get("DATABASE_URL", "").strip()
        if not database_url:
            raise ValueError("DATABASE_URL is required.")

        return cls(database_url=database_url, redis_url=source.get("REDIS_URL", "").strip() or None)


def ipva_rates_provider(config: ConfigProxy) -> RatesProvider:
    """Returns a provider that reads the IPVA rates from the in-memory configuration."""

    def provide() -> InterestRates:
        return InterestRates(config.get(IPVA_RATE_PER_DAY), config.get(IPVA_CAP_RATIO))

    return provide


def multa_rates_provider(config: ConfigProxy) -> RatesProvider:
    """Returns a provider that reads the MULTA rate (no cap) from the in-memory configuration."""

    def provide() -> InterestRates:
        return InterestRates(config.get(MULTA_RATE_PER_DAY))

    return provide
