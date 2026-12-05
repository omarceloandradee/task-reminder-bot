from datetime import timedelta

import pytest

from config import Settings


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr("config.load_dotenv", lambda: None)
    for name in (
        "BOT_TIMEZONE",
        "REMINDER_INTERVAL_SECONDS",
        "REMINDER_GRACE_HOURS",
        "REMINDER_MAX_ATTEMPTS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "example-telegram-secret")
    monkeypatch.setenv("SUPABASE_KEY", "example-database-secret")
    monkeypatch.setenv("SUPABASE_URL", "http://127.0.0.1:54321")
    return monkeypatch


def test_defaults_and_repr_redact_configuration(env):
    settings = Settings.from_env()
    assert settings.max_attempts == 3
    assert settings.grace == timedelta(hours=24)
    assert settings.interval_seconds == 15
    assert settings.timezone.key == "America/Sao_Paulo"
    assert "example-" not in repr(settings)
    assert "127.0.0.1" not in repr(settings)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("BOT_TIMEZONE", "Unknown/Zone"),
        ("REMINDER_INTERVAL_SECONDS", "0"),
        ("REMINDER_INTERVAL_SECONDS", "301"),
        ("REMINDER_GRACE_HOURS", "nan"),
        ("REMINDER_GRACE_HOURS", "169"),
        ("REMINDER_MAX_ATTEMPTS", "11"),
        ("TELEGRAM_BOT_TOKEN", "your-botfather-token"),
        ("SUPABASE_URL", "http://example.invalid"),
        ("SUPABASE_URL", "https://user:secret@example.invalid"),
    ],
)
def test_config_validation(env, name, value):
    env.setenv(name, value)
    with pytest.raises(ValueError, match=name) as error:
        Settings.from_env()
    assert value not in str(error.value) or value.isdecimal()
