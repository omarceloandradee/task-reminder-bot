import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from bot.models.task import InputError, validate_description

CLOCK = re.compile(r"([0-9]{1,2})(?:(h)([0-9]{2})?|:([0-9]{2}))", re.IGNORECASE)
EXPRESSION = re.compile(
    r"\b(?:(?P<tomorrow>amanhã)\s+às\s+(?P<tomorrow_time>[^\s,;!?]+)"
    r"|às\s+(?P<today_time>[+-]?[0-9][^\s,;!?]*)"
    r"|daqui\s+(?:a\s+)?(?P<amount>[+-]?[0-9][^\s,;!?]*)"
    r"(?:\s+(?P<unit>[^\s,;!?]+))?)",
    re.IGNORECASE,
)
MAX_RELATIVE = timedelta(days=365)
INVALID_CLOCK_MESSAGE = (
    "Horário inválido. Use 09:30, 9h ou 9h30, com horas de 0 a 23 e minutos de 0 a 59."
)


@dataclass(frozen=True)
class ParsedReminder:
    description: str
    due_at: datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


class TimeParser:
    def __init__(self, timezone: ZoneInfo, clock: Callable[[], datetime] = utc_now):
        self.timezone = timezone
        self.clock = clock

    def parse(self, text: str) -> ParsedReminder:
        matches = list(EXPRESSION.finditer(text))
        if len(matches) != 1:
            raise InputError(
                "Informe um único horário, por exemplo: amanhã às 09:30 ou daqui 2 horas."
            )
        match = matches[0]
        description = validate_description(
            f"{text[: match.start()].rstrip(' ,;–-')} {text[match.end() :].lstrip(' ,;–-')}"
        )
        now = self.clock().astimezone(UTC)
        if match["amount"] is not None:
            return ParsedReminder(description, now + self._relative(match["amount"], match["unit"]))

        raw_time = match["tomorrow_time"] or match["today_time"]
        clock = CLOCK.fullmatch(raw_time.removesuffix("."))
        if not clock:
            raise InputError(INVALID_CLOCK_MESSAGE)
        hour = int(clock[1])
        minute = int(clock[3] or clock[4] or "0")
        if hour > 23 or minute > 59:
            raise InputError(INVALID_CLOCK_MESSAGE)
        local_now = now.astimezone(self.timezone)
        day = local_now.date() + timedelta(days=bool(match["tomorrow"]))
        scheduled = datetime.combine(day, time(hour, minute))
        if not match["tomorrow"] and scheduled <= local_now.replace(tzinfo=None):
            scheduled += timedelta(days=1)
        return ParsedReminder(description, self._local_to_utc(scheduled))

    @staticmethod
    def _relative(amount: str, unit: str | None) -> timedelta:
        unit = (unit or "").casefold().removesuffix(".")
        if not re.fullmatch(r"[0-9]{1,6}", amount) or unit not in {
            "hora",
            "horas",
            "minuto",
            "minutos",
        }:
            raise InputError("Use um intervalo positivo em horas ou minutos.")
        duration = timedelta(minutes=int(amount) * (60 if unit.startswith("hora") else 1))
        if not timedelta(0) < duration <= MAX_RELATIVE:
            raise InputError("O intervalo deve estar entre 1 minuto e 365 dias.")
        return duration

    def _local_to_utc(self, local: datetime) -> datetime:
        candidates = set()
        for fold in (0, 1):
            instant = local.replace(tzinfo=self.timezone, fold=fold).astimezone(UTC)
            if instant.astimezone(self.timezone).replace(tzinfo=None) == local:
                candidates.add(instant)
        if len(candidates) != 1:
            raise InputError(
                "Horário local inexistente ou ambíguo nesse fuso. Escolha outro horário."
            )
        return candidates.pop()
