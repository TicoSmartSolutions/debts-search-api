"""Tests of the search cache (Redis adapter, null adapter and the cached entry)."""

import logging
from typing import Any
from uuid import UUID

import pytest
from app.cache import (
    KEY_PREFIX,
    CachedSearch,
    NullSearchCache,
    RedisSearchCache,
)
from fakeredis import FakeAsyncRedis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError

from tests.factories import NOW, PLATE, PROVIDER_RESPONDED_AT, acceptance_debts, make_debt

SEARCH_ID_TEXT = "6983c1c4-b6f5-47f7-b8de-f66c08d29029"
TTL_SECONDS = 600
MASKED_PLATE = "ABC***4"


class BrokenRedis:
    """Redis client whose every call fails with the given error (an outage)."""

    def __init__(self, error: BaseException) -> None:
        """Creates the client that raises ``error``."""

        self._error = error

    async def get(self, *_args: Any, **_kwargs: Any) -> str | None:
        """Fails like an unreachable Redis."""

        raise self._error

    async def set(self, *_args: Any, **_kwargs: Any) -> None:
        """Fails like an unreachable Redis."""

        raise self._error


def make_entry() -> CachedSearch:
    """Builds the cache entry of the acceptance debts."""

    return CachedSearch.from_domain(UUID(SEARCH_ID_TEXT), PROVIDER_RESPONDED_AT, acceptance_debts())


def test_entry_keeps_debts_without_interest_and_converts_back_to_the_domain() -> None:
    """O que vai para o cache volta igual: os mesmos débitos, sem juros, e o momento da resposta do
    provedor."""

    # Arrange
    entry = make_entry()

    # Act
    debts = entry.to_domain_debts()

    # Assert
    assert debts == acceptance_debts()
    assert entry.provider_responded_at == PROVIDER_RESPONDED_AT
    assert str(entry.search_id) == SEARCH_ID_TEXT


async def test_redis_cache_stores_and_returns_the_entry_with_the_ttl(
    fake_redis: FakeAsyncRedis,
) -> None:
    """O resultado guardado no cache é devolvido na consulta seguinte e expira no tempo
    configurado."""

    # Arrange
    cache = RedisSearchCache(fake_redis)
    entry = make_entry()

    # Act
    await cache.put(PLATE, entry, TTL_SECONDS)
    found = await cache.get(PLATE)

    # Assert
    assert found == entry
    assert 0 < await fake_redis.ttl(f"{KEY_PREFIX}{PLATE}") <= TTL_SECONDS
    assert KEY_PREFIX == "debts-search:plate:"


async def test_redis_cache_keeps_a_plate_without_debts(fake_redis: FakeAsyncRedis) -> None:
    """Uma placa sem débitos também é guardada no cache, para não consultar os provedores de
    novo."""

    # Arrange
    cache = RedisSearchCache(fake_redis)
    entry = CachedSearch.from_domain(make_entry().search_id, NOW, [])

    # Act
    await cache.put(PLATE, entry, TTL_SECONDS)
    found = await cache.get(PLATE)

    # Assert
    assert found is not None
    assert found.debts == []


async def test_redis_cache_miss_returns_nothing(cache: RedisSearchCache) -> None:
    """Uma placa que nunca foi guardada não encontra nada no cache."""

    # Arrange / Act
    found = await cache.get(PLATE)

    # Assert
    assert found is None


async def test_corrupt_cache_value_is_a_miss_with_a_warning(
    fake_redis: FakeAsyncRedis, caplog: pytest.LogCaptureFixture
) -> None:
    """Um dado inválido no cache é tratado como se não houvesse nada e a placa aparece mascarada no
    aviso."""

    # Arrange
    await fake_redis.set(f"{KEY_PREFIX}{PLATE}", '{"search_id": "not-a-uuid"}')
    cache = RedisSearchCache(fake_redis)

    # Act
    with caplog.at_level(logging.WARNING):
        found = await cache.get(PLATE)

    # Assert
    assert found is None
    record = next(item for item in caplog.records if item.message == "cache_entry_invalid")
    assert record.plate == MASKED_PLATE  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "error", [RedisConnectionError("down"), RedisError("boom"), OSError("net"), TimeoutError()]
)
async def test_redis_failure_on_read_is_a_miss_with_a_warning(
    error: BaseException, caplog: pytest.LogCaptureFixture
) -> None:
    """Com o Redis fora do ar a consulta segue sem cache, e o aviso não traz a placa inteira."""

    # Arrange
    cache = RedisSearchCache(BrokenRedis(error))  # type: ignore[arg-type]

    # Act
    with caplog.at_level(logging.WARNING):
        found = await cache.get(PLATE)

    # Assert
    assert found is None
    record = next(item for item in caplog.records if item.message == "cache_unavailable")
    assert record.operation == "get"  # type: ignore[attr-defined]
    assert record.plate == MASKED_PLATE  # type: ignore[attr-defined]
    assert record.error_type == type(error).__name__  # type: ignore[attr-defined]
    assert PLATE not in caplog.text


@pytest.mark.parametrize("error", [RedisConnectionError("down"), OSError("net"), TimeoutError()])
async def test_redis_failure_on_write_is_only_logged(
    error: BaseException, caplog: pytest.LogCaptureFixture
) -> None:
    """Se o Redis falhar ao guardar o resultado, nada quebra: só fica um aviso no registro."""

    # Arrange
    cache = RedisSearchCache(BrokenRedis(error))  # type: ignore[arg-type]

    # Act
    with caplog.at_level(logging.WARNING):
        await cache.put(PLATE, make_entry(), TTL_SECONDS)

    # Assert
    record = next(item for item in caplog.records if item.message == "cache_unavailable")
    assert record.operation == "put"  # type: ignore[attr-defined]


async def test_null_cache_never_stores_anything() -> None:
    """Sem Redis configurado, o cache nunca guarda nem devolve nada."""

    # Arrange
    cache = NullSearchCache()

    # Act
    await cache.put(PLATE, make_entry(), TTL_SECONDS)
    found = await cache.get(PLATE)

    # Assert
    assert found is None


def test_debt_without_the_interest_fields_is_what_the_cache_keeps() -> None:
    """O cache guarda só o valor original do débito, nunca o valor com juros."""

    # Arrange
    entry = CachedSearch.from_domain(make_entry().search_id, NOW, [make_debt()])

    # Act
    stored = entry.model_dump(mode="json")["debts"][0]

    # Assert
    assert "updated_amount" not in stored
    assert stored["original_amount"] == "1500.00"
