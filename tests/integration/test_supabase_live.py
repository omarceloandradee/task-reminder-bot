"""Opt-in tests against a freshly reset loopback Supabase Data API."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from uuid import uuid4

import pytest

from bot.services.supabase import connect
from bot.services.task_service import TaskService
from config import LOOPBACK_HOSTS, Settings


@pytest.mark.asyncio
async def test_live_isolation_idempotency_and_atomic_claim():
    url = os.getenv("TEST_SUPABASE_URL")
    key = os.getenv("TEST_SUPABASE_BACKEND_KEY")
    if not url and not key:
        if os.getenv("GITHUB_ACTIONS") == "true":
            pytest.fail("The GitHub Actions Data API job requires explicit local credentials.")
        pytest.skip("No isolated real Supabase Data API configured")
    if not (url and key) or urlsplit(url).hostname not in LOOPBACK_HOSTS:
        pytest.fail("Use a disposable loopback Supabase Data API and its local backend key.")

    settings = Settings("123:fake", url, key)
    owner = str(uuid4().int % 10**12 + 1)
    chat = int(owner) + 10**12
    due = datetime.now(UTC) - timedelta(seconds=1)
    async with (
        connect(settings) as first_client,
        connect(settings) as second_client,
    ):
        first, second = TaskService(first_client), TaskService(second_client)
        await first.check_schema()
        assert sorted(
            await asyncio.gather(
                first.create(owner, chat, 1, "Lembrete sintético", due),
                second.create(owner, chat, 1, "Lembrete sintético", due),
            )
        ) == [False, True]
        page, more = await first.list_page(owner, 1)
        assert not more and len(page) == 1
        task = page[0]
        assert task.owner_id == owner and task.chat_id == chat
        other = str(int(owner) + 1)
        assert await second.list_page(other, 1) == ([], False)
        assert not await second.complete(other, task.reference)
        assert not await second.remove(other, task.reference)
        assert not await second.edit(other, task.reference, chat, description="Outro")
        results = await asyncio.gather(first.claim(86400, 3), second.claim(86400, 3))
        reserved = [item for item in results if item is not None]
        assert len(reserved) == 1 and reserved[0].id == task.id
        original = reserved[0]
        assert original.attempts == 1 and original.reservation is not None

        # Age this synthetic reservation without waiting for the production lease.
        await (
            first_client.table("tasks")
            .update({"reservation_until": (datetime.now(UTC) - timedelta(seconds=1)).isoformat()})
            .eq("id", str(task.id))
            .execute()
        )
        recovered = await second.claim(86400, 3)
        assert recovered is not None and recovered.id == task.id
        assert recovered.attempts == 2 and recovered.reservation != original.reservation
        assert not await first.finish(original, message_id=900)
        assert await second.finish(recovered, error="telegram_rate_limit", retry_seconds=120)
        assert await first.claim(86400, 3) is None

        await (
            first_client.table("tasks")
            .update({"next_attempt_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat()})
            .eq("id", str(task.id))
            .execute()
        )
        final = await first.claim(86400, 3)
        assert final is not None and final.id == task.id and final.attempts == 3
        assert await first.finish(final, message_id=901)
        assert not await second.finish(final, message_id=902)
        assert await first.remove(owner, task.reference)
        assert not await second.create(owner, chat, 1, "Mesmo após exclusão", due)
        assert await first.list_page(owner, 1) == ([], False)
