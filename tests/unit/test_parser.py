from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from bot.models.task import InputError
from bot.services.parser import TimeParser

NOW = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)


@pytest.fixture
def parser():
    return TimeParser(ZoneInfo("America/Sao_Paulo"), lambda: NOW)


@pytest.mark.parametrize(
    ("phrase", "day", "hour", "minute"),
    [
        ("Revisar às 15h", 4, 18, 0),
        ("Revisar às 15h05", 4, 18, 5),
        ("Revisar amanhã às 09:30", 5, 12, 30),
        ("Revisar às 12h", 5, 15, 0),
        ("Revisar às 11:59", 5, 14, 59),
        ("Revisar às 00:00", 5, 3, 0),
        ("Revisar às 23:59", 5, 2, 59),
        ("Revisar daqui 2 horas", 4, 17, 0),
        ("Revisar daqui a 1 minuto", 4, 15, 1),
        ("Revisar às 09:30.", 5, 12, 30),
    ],
)
def test_absolute_and_relative_time(parser, phrase, day, hour, minute):
    result = parser.parse(phrase)
    assert result.description == "Revisar"
    assert result.due_at == datetime(2026, 12, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    "phrase",
    [
        " sem data ",
        "Revisar às 25h",
        "Revisar amanhã às 12:60",
        "Revisar às 09:5",
        "Revisar às 09:",
        "Revisar às 09:300",
        "daqui 0 minutos",
        "Revisar daqui 0 minutos",
        "às 15h",
        "Revisar daqui -2 minutos",
        "Revisar daqui 99999999999999999 horas",
        "Revisar daqui 9000 horas",
        "Revisar às 09:30 e às 14h",
        "Revisar daqui 2 horas e amanhã às 9h",
        "x" * 501 + " às 15h",
    ],
)
def test_invalid_inputs_are_domain_errors(parser, phrase):
    with pytest.raises(InputError):
        parser.parse(phrase)


@pytest.mark.parametrize(
    ("now", "phrase"),
    [
        (datetime(2026, 3, 8, 5, tzinfo=UTC), "Revisar às 02:30"),
        (datetime(2026, 11, 1, 4, tzinfo=UTC), "Revisar às 01:30"),
    ],
)
def test_rejects_nonexistent_and_ambiguous_civil_time(now, phrase):
    parser = TimeParser(ZoneInfo("America/New_York"), lambda: now)
    with pytest.raises(InputError, match="ambíguo"):
        parser.parse(phrase)


def test_relative_time_follows_elapsed_utc_across_dst():
    now = datetime(2026, 3, 8, 6, 30, tzinfo=UTC)
    parser = TimeParser(ZoneInfo("America/New_York"), lambda: now)
    assert parser.parse("Revisar daqui 2 horas").due_at == datetime(2026, 3, 8, 8, 30, tzinfo=UTC)
