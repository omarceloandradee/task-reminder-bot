import os
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value.startswith("your-"):
        raise ValueError(f"Configure {name}.")
    return value


def bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
        if minimum <= value <= maximum:
            return value
    except ValueError:
        pass
    raise ValueError(f"{name} deve ser um inteiro entre {minimum} e {maximum}.")


@dataclass(frozen=True)
class Settings:
    telegram_token: str = field(repr=False)
    supabase_url: str = field(repr=False)
    supabase_key: str = field(repr=False)
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("America/Sao_Paulo"))
    interval_seconds: int = 15
    grace: timedelta = timedelta(hours=24)
    max_attempts: int = 3

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        url = required("SUPABASE_URL")
        try:
            parsed = urlsplit(url)
            valid_url = (
                parsed.hostname
                and ("@" not in parsed.netloc)
                and parsed.path in ("", "/")
                and not (parsed.query or parsed.fragment)
                and (
                    parsed.scheme == "https"
                    or (parsed.scheme == "http" and parsed.hostname in LOOPBACK_HOSTS)
                )
            )
            _ = parsed.port
        except ValueError:
            valid_url = False
        if not valid_url:
            raise ValueError("Configure SUPABASE_URL com HTTPS ou HTTP local.")
        try:
            timezone = ZoneInfo(os.getenv("BOT_TIMEZONE", "America/Sao_Paulo"))
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("BOT_TIMEZONE deve ser um fuso IANA válido.") from None

        return cls(
            telegram_token=required("TELEGRAM_BOT_TOKEN"),
            supabase_url=url,
            supabase_key=required("SUPABASE_KEY"),
            timezone=timezone,
            interval_seconds=bounded_int("REMINDER_INTERVAL_SECONDS", 15, 1, 300),
            grace=timedelta(hours=bounded_int("REMINDER_GRACE_HOURS", 24, 1, 168)),
            max_attempts=bounded_int("REMINDER_MAX_ATTEMPTS", 3, 1, 10),
        )
