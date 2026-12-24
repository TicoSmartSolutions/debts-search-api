"""Search cache by plate (cache-aside, RNF-11).

The cache keeps the debts exactly as the fetcher found them, **without interest**, plus the id of
the search that produced them and the moment the provider answered. Interest and days overdue are
computed on every response, so a cached result always leaves with the days overdue of the day.

The cache is an optimization, never a dependency: ``RedisSearchCache`` turns every Redis failure
(down, slow, corrupt value) into a miss or a skipped write and logs a warning, so a query still
works with Redis off. ``NullSearchCache`` is used when no ``REDIS_URL`` is configured.
"""

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Final, Protocol
from uuid import UUID

from pydantic import AwareDatetime, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from vehicle_debts_common.contracts.base import ContractModel
from vehicle_debts_common.contracts.events import FoundDebt
from vehicle_debts_common.plate import mask_plate

from app.domain.interest import Debt

KEY_PREFIX: Final = "debts-search:plate:"
logger = logging.getLogger(__name__)


class CachedSearch(ContractModel):
    """A completed search as stored in Redis (debts without interest)."""

    search_id: UUID
    provider_responded_at: AwareDatetime
    debts: list[FoundDebt]

    @classmethod
    def from_domain(
        cls, search_id: UUID, provider_responded_at: datetime, debts: Sequence[Debt]
    ) -> "CachedSearch":
        """Builds the cache entry of a completed search."""

        return cls(
            search_id=search_id,
            provider_responded_at=provider_responded_at,
            debts=[
                FoundDebt(
                    type=debt.type,
                    original_amount=debt.original_amount,
                    due_date=debt.due_date,
                    fetcher=debt.fetcher,
                    family=debt.family,
                )
                for debt in debts
            ],
        )

    def to_domain_debts(self) -> list[Debt]:
        """Returns the cached debts as domain objects."""

        return [
            Debt(
                type=debt.type,
                original_amount=debt.original_amount,
                due_date=debt.due_date,
                fetcher=debt.fetcher,
                family=debt.family,
            )
            for debt in self.debts
        ]


class SearchCache(Protocol):
    """Port of the search cache: lookups and writes never raise because of the cache backend."""

    async def get(self, plate: str) -> CachedSearch | None:
        """Returns the cached search of the plate, or ``None`` (miss or cache unavailable)."""
        ...

    async def put(self, plate: str, entry: CachedSearch, ttl_seconds: int) -> None:
        """Stores the entry for ``ttl_seconds``; a failure is logged and ignored."""
        ...


class NullSearchCache:
    """Cache that never stores anything (no Redis configured)."""

    async def get(self, plate: str) -> CachedSearch | None:
        """Always a miss."""

        return None

    async def put(self, plate: str, entry: CachedSearch, ttl_seconds: int) -> None:
        """Does nothing."""


class RedisSearchCache:
    """Redis adapter of ``SearchCache`` that contains every backend failure."""

    def __init__(self, client: Redis) -> None:
        """Creates the cache.

        Args:
            client: Redis client with short socket timeouts, so an outage costs milliseconds.
        """

        self._client = client

    async def get(self, plate: str) -> CachedSearch | None:
        """Reads and parses the entry; any Redis or parsing failure is a miss."""

        try:
            raw = await self._client.get(_key(plate))
        except (RedisError, OSError, TimeoutError) as error:
            _log_unavailable("get", plate, error)
            return None

        if raw is None:
            return None

        try:
            return CachedSearch.model_validate_json(raw)
        except ValidationError:
            logger.warning("cache_entry_invalid", extra={"plate": mask_plate(plate)})
            return None

    async def put(self, plate: str, entry: CachedSearch, ttl_seconds: int) -> None:
        """Writes the entry with the TTL; a failure is only logged."""

        try:
            await self._client.set(_key(plate), entry.model_dump_json(), ex=ttl_seconds)
        except (RedisError, OSError, TimeoutError) as error:
            _log_unavailable("put", plate, error)


def _key(plate: str) -> str:
    """Returns the Redis key of a normalized plate."""

    return f"{KEY_PREFIX}{plate}"


def _log_unavailable(operation: str, plate: str, error: Exception) -> None:
    """Logs that the cache could not be used (the query goes on without it)."""

    logger.warning(
        "cache_unavailable",
        extra={
            "operation": operation,
            "plate": mask_plate(plate),
            "error_type": type(error).__name__,
        },
    )
