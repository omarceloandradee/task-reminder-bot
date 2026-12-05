import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import httpx
import pytest
from telegram import Bot
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter

from bot.models.task import DeliveryState, Task
from bot.services.scheduler import ReminderScheduler
from bot.services.supabase import connect
from bot.services.task_service import RepositoryError, TaskService
from config import Settings

NOW = datetime(2026, 12, 4, 15, tzinfo=UTC)
SETTINGS = Settings("123:fake", "http://127.0.0.1", "fake")
RESERVED = Task(
    UUID(int=1),
    4,
    "51",
    63,
    "Revisar *relatório*",
    NOW,
    "pendente",
    DeliveryState.RESERVED,
    1,
    UUID(int=2),
)


@pytest.fixture
def delivery(monkeypatch):
    monkeypatch.setenv("PTB_TIMEDELTA", "true")
    tasks = AsyncMock(spec=TaskService)
    tasks.delivery_lock = asyncio.Lock()
    tasks.claim.side_effect = [RESERVED, None]
    tasks.finish.return_value = True
    bot = AsyncMock(spec=Bot)
    bot.send_message.return_value = SimpleNamespace(message_id=33)
    return tasks, bot


@pytest.mark.asyncio
async def test_new_scheduler_sweeps_and_sends_already_persisted_reminder(delivery):
    tasks, bot = delivery
    await ReminderScheduler(tasks, SETTINGS).process(bot)
    tasks.sweep.assert_awaited_once_with(86400, 3)
    bot.send_message.assert_awaited_once_with(chat_id=63, text="⏰ Lembrete: Revisar *relatório*")
    tasks.finish.assert_awaited_once_with(RESERVED, message_id=33)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error_type", "argument", "attempts", "code", "delay"),
    [
        (NetworkError, "secret", 1, "telegram_network", 15),
        (NetworkError, "secret", 2, "telegram_network", 30),
        (NetworkError, "secret", 3, "telegram_network", None),
        (Forbidden, "secret", 1, "telegram_rejected", None),
        (BadRequest, "secret", 1, "telegram_rejected", None),
        (RetryAfter, 42, 1, "telegram_rate_limit", 42),
    ],
    ids=[
        "network-first",
        "network-second",
        "network-exhausted",
        "forbidden",
        "bad-request",
        "rate-limit",
    ],
)
async def test_delivery_failures_are_classified(
    delivery, caplog, error_type, argument, attempts, code, delay
):
    tasks, bot = delivery
    reminder = replace(RESERVED, attempts=attempts)
    tasks.claim.side_effect = [reminder, None]
    bot.send_message.side_effect = error_type(argument)
    await ReminderScheduler(tasks, SETTINGS, lambda: NOW).process(bot)
    tasks.finish.assert_awaited_once_with(reminder, error=code, retry_seconds=delay)
    assert "secret" not in caplog.text


@pytest.mark.asyncio
async def test_rate_limit_pauses_worker_until_retry_after(delivery):
    tasks, bot = delivery
    bot.send_message.side_effect = RetryAfter(42)
    now = NOW
    scheduler = ReminderScheduler(tasks, SETTINGS, lambda: now)
    await scheduler.process(bot)
    now += timedelta(seconds=41)
    await scheduler.process(bot)
    assert tasks.claim.await_count == 1
    now += timedelta(seconds=1)
    await scheduler.process(bot)
    assert tasks.claim.await_count == 2


@pytest.mark.asyncio
async def test_database_failure_after_acceptance_leaves_reservation_for_recovery(delivery):
    tasks, bot = delivery
    tasks.finish.side_effect = RepositoryError("temporary")
    await ReminderScheduler(tasks, SETTINGS).process(bot)
    tasks.claim.assert_awaited_once()
    tasks.finish.assert_awaited_once_with(RESERVED, message_id=33)
    bot.send_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_database_failure_before_claim_sends_nothing(delivery):
    tasks, bot = delivery
    tasks.sweep.side_effect = RepositoryError("temporary")
    await ReminderScheduler(tasks, SETTINGS).process(bot)
    tasks.claim.assert_not_awaited()
    bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["edit", "remove", "complete"])
async def test_task_mutation_waits_for_an_in_flight_send(monkeypatch, operation):
    sending = asyncio.Event()
    release = asyncio.Event()
    mutation_started = asyncio.Event()
    writes = []

    def transport(request):
        writes.append(request.url.path)
        if request.url.path.endswith("/complete_task"):
            return httpx.Response(200, json=True)
        return httpx.Response(200, json=[{"id": str(RESERVED.id)}])

    async def send_message(**kwargs):
        sending.set()
        await release.wait()
        return SimpleNamespace(message_id=33)

    async with connect(SETTINGS, httpx.MockTransport(transport)) as client:
        tasks = TaskService(client)
        monkeypatch.setattr(tasks, "sweep", AsyncMock())
        monkeypatch.setattr(tasks, "claim", AsyncMock(side_effect=[RESERVED, None]))
        finish = AsyncMock(return_value=True)
        monkeypatch.setattr(tasks, "finish", finish)
        bot = AsyncMock(spec=Bot)
        bot.send_message.side_effect = send_message

        async def mutate():
            mutation_started.set()
            if operation == "edit":
                return await tasks.edit("51", 4, 63, description="Alterada")
            return await getattr(tasks, operation)("51", 4)

        async with asyncio.timeout(5), asyncio.TaskGroup() as group:
            group.create_task(ReminderScheduler(tasks, SETTINGS).process(bot))
            await sending.wait()
            mutation = group.create_task(mutate())
            await mutation_started.wait()
            assert not writes
            assert not mutation.done()
            release.set()
        assert mutation.result()
        assert len(writes) == 1
        finish.assert_awaited_once_with(RESERVED, message_id=33)
