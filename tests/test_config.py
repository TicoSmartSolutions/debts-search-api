"""Tests of the environment settings and the configuration keys read from the database."""

from decimal import Decimal

import pytest
from app.config import (
    CACHE_TTL_SECONDS,
    CONFIG_KEYS,
    DEFAULT_CACHE_TTL_SECONDS,
    DEFAULT_NOTIFICATION_GRACE_SECONDS,
    DEFAULT_SEARCH_DEADLINE_SECONDS,
    IPVA_CAP_RATIO,
    IPVA_RATE_PER_DAY,
    MULTA_RATE_PER_DAY,
    NOTIFICATION_GRACE_SECONDS,
    SEARCH_DEADLINE_SECONDS,
    Settings,
    ipva_rates_provider,
    multa_rates_provider,
)
from vehicle_debts_common.config_proxy import ConfigProxy

from tests.conftest import SetConfig

DATABASE_URL = "postgresql://user:secret@localhost:5432/debts"
REDIS_URL = "redis://localhost:6379/0"


def test_settings_read_the_database_and_redis_urls() -> None:
    """Com o banco e o Redis informados, o serviço sobe com as duas conexões configuradas."""

    # Arrange
    environ = {"DATABASE_URL": f"  {DATABASE_URL} ", "REDIS_URL": REDIS_URL}

    # Act
    settings = Settings.from_env(environ)

    # Assert
    assert settings.database_url == DATABASE_URL
    assert settings.redis_url == REDIS_URL


@pytest.mark.parametrize("redis_value", [None, "", "   "])
def test_settings_without_redis_disable_the_cache(redis_value: str | None) -> None:
    """Sem o endereço do Redis, o cache fica desligado e o serviço funciona mesmo assim."""

    # Arrange
    environ = {"DATABASE_URL": DATABASE_URL}
    if redis_value is not None:
        environ["REDIS_URL"] = redis_value

    # Act
    settings = Settings.from_env(environ)

    # Assert
    assert settings.redis_url is None


@pytest.mark.parametrize("database_value", [None, "", "  "])
def test_settings_require_the_database_url(database_value: str | None) -> None:
    """Sem o endereço do banco de dados o serviço se recusa a subir."""

    # Arrange
    environ = {} if database_value is None else {"DATABASE_URL": database_value}

    # Act / Assert
    with pytest.raises(ValueError, match="DATABASE_URL is required"):
        Settings.from_env(environ)


def test_settings_read_the_process_environment_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Quando nenhum ambiente é informado, o serviço lê as variáveis do próprio processo."""

    # Arrange
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("REDIS_URL", raising=False)

    # Act
    settings = Settings.from_env()

    # Assert
    assert settings.database_url == DATABASE_URL
    assert settings.redis_url is None


def test_config_defaults_are_the_documented_ones(config: ConfigProxy) -> None:
    """Sem nada gravado no banco, valem os padrões: cache de 1500 s (25 min), prazo de 300 s e
    tolerância de 10 s para avisar."""

    # Arrange / Act
    values = (
        config.get(CACHE_TTL_SECONDS),
        config.get(SEARCH_DEADLINE_SECONDS),
        config.get(NOTIFICATION_GRACE_SECONDS),
    )

    # Assert
    assert values == (
        DEFAULT_CACHE_TTL_SECONDS,
        DEFAULT_SEARCH_DEADLINE_SECONDS,
        DEFAULT_NOTIFICATION_GRACE_SECONDS,
    )
    assert DEFAULT_CACHE_TTL_SECONDS == 1500
    assert DEFAULT_SEARCH_DEADLINE_SECONDS == 300
    assert DEFAULT_NOTIFICATION_GRACE_SECONDS == 10


def test_every_config_key_has_a_unique_name() -> None:
    """Cada chave de configuração tem um nome só, para não haver dois valores para a mesma
    regra."""

    # Arrange / Act
    names = [key.name for key in CONFIG_KEYS]

    # Assert
    assert len(names) == len(set(names)) == 6


async def test_ipva_rates_follow_the_database_configuration(
    config: ConfigProxy, set_config: SetConfig
) -> None:
    """A taxa diária e o teto do IPVA mudam assim que a configuração do banco muda."""

    # Arrange
    provider = ipva_rates_provider(config)
    default_rates = provider()

    # Act
    await set_config(IPVA_RATE_PER_DAY, Decimal("0.005"))
    await set_config(IPVA_CAP_RATIO, Decimal("0.5"))
    changed_rates = provider()

    # Assert
    assert (default_rates.rate_per_day, default_rates.cap_ratio) == (
        Decimal("0.0033"),
        Decimal("0.20"),
    )
    assert (changed_rates.rate_per_day, changed_rates.cap_ratio) == (
        Decimal("0.005"),
        Decimal("0.5"),
    )


async def test_multa_rate_follows_the_database_configuration_and_has_no_cap(
    config: ConfigProxy, set_config: SetConfig
) -> None:
    """A taxa diária da multa muda com a configuração do banco e continua sem teto."""

    # Arrange
    provider = multa_rates_provider(config)

    # Act
    await set_config(MULTA_RATE_PER_DAY, Decimal("0.02"))
    rates = provider()

    # Assert
    assert rates.rate_per_day == Decimal("0.02")
    assert rates.cap_ratio is None


async def test_invalid_config_value_keeps_the_default(
    config: ConfigProxy, set_config: SetConfig
) -> None:
    """Um valor inválido gravado no banco é ignorado e o padrão do código continua valendo."""

    # Arrange / Act
    await set_config(IPVA_RATE_PER_DAY, Decimal("7"))

    # Assert
    assert config.get(IPVA_RATE_PER_DAY) == Decimal("0.0033")
