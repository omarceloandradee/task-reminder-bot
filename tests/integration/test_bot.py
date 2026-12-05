import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import pytest
import pytest_asyncio
from telegram import Update
from telegram.error import NetworkError
from telegram.request import HTTPXRequest

from bot.handlers.common import Services
from bot.models.task import DeliveryState, Task
from bot.services.parser import TimeParser
from bot.services.supabase import connect
from bot.services.task_service import TaskService
from config import Settings
from main import build_application

SETTINGS = Settings("123:fake", "http://127.0.0.1:54321", "fake")
NOW = datetime(2026, 12, 4, 15, tzinfo=UTC)


@pytest.fixture
def telegram_api(monkeypatch):
    replies = []

    async def fake_request(self, url, method, request_data=None, **kwargs):
        endpoint = url.rsplit("/", 1)[-1]
        if endpoint == "getMe":
            result = {"id": 123, "is_bot": True, "first_name": "Bot", "username": "example_bot"}
        elif endpoint == "setMyCommands":
            result = True
        else:
            assert endpoint == "sendMessage"
            parameters = request_data.parameters
            replies.append(parameters)
            assert "parse_mode" not in parameters
            result = {
                "message_id": 200 + len(replies),
                "date": int(NOW.timestamp()),
                "chat": {"id": parameters["chat_id"], "type": "private"},
                "text": parameters["text"],
            }
        return 200, json.dumps({"ok": True, "result": result}).encode()

    monkeypatch.setattr(HTTPXRequest, "do_request", fake_request)
    return replies


@pytest_asyncio.fixture
async def bot(telegram_api):
    application = build_application(SETTINGS)
    tasks = AsyncMock(spec=TaskService)
    tasks.create.return_value = True
    application.bot_data["services"] = Services(
        tasks,
        TimeParser(ZoneInfo("America/Sao_Paulo"), lambda: NOW),
    )
    async with application:
        yield application, tasks, telegram_api


async def dispatch(application, message_id, text, *, owner=51, private=True):
    chat_id = 63 if private else -63
    message = {
        "message_id": message_id,
        "date": int(NOW.timestamp()),
        "chat": {"id": chat_id, "type": "private" if private else "group"},
        "from": {"id": owner, "is_bot": False, "first_name": "Pessoa"},
        "text": text,
    }
    if text.startswith("/"):
        message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    await application.process_update(
        Update.de_json({"update_id": message_id, "message": message}, application.bot)
    )


@pytest.mark.asyncio
async def test_reminder_validation_guided_direct_and_replay(bot):
    application, tasks, replies = bot
    await dispatch(application, 1, "/lembrar sem horário")
    await dispatch(application, 2, "/lembrar")
    await dispatch(application, 3, "Reunião às 09:5")
    tasks.create.assert_not_awaited()
    await dispatch(application, 4, "Reunião *_* daqui 2 horas")
    tasks.create.assert_awaited_once_with(
        "51", 63, 4, "Reunião *_*", datetime(2026, 12, 4, 17, tzinfo=UTC)
    )
    assert "Lembrete registrado" in replies[-1]["text"]
    assert "*_*" in replies[-1]["text"]

    tasks.create.return_value = False
    await dispatch(application, 5, "/lembrar Reunião *_* daqui 2 horas")
    assert replies[-1]["text"] == "Esta mensagem já foi processada."


@pytest.mark.asyncio
@pytest.mark.parametrize("guided", [False, True], ids=["direct", "guided"])
@pytest.mark.parametrize("reply_fails", [False, True], ids=["normal-reply", "network-error"])
async def test_reminder_rejects_99h_without_creating_task(
    bot, monkeypatch, caplog, guided, reply_fails
):
    application, tasks, replies = bot
    if guided:
        await dispatch(application, 1, "/lembrar")

    if reply_fails:
        original_request = HTTPXRequest.do_request
        remaining_failures = 1

        async def fail_first_reply(self, url, method, request_data=None, **kwargs):
            nonlocal remaining_failures
            if remaining_failures and url.endswith("/sendMessage"):
                remaining_failures -= 1
                raise NetworkError("synthetic validation reply failure")
            return await original_request(self, url, method, request_data, **kwargs)

        monkeypatch.setattr(HTTPXRequest, "do_request", fail_first_reply)

    prefix = "" if guided else "/lembrar "
    await dispatch(application, 2, f"{prefix}Homologação às 99h")
    assert replies[-1]["text"] == (
        "Horário inválido. Use 09:30, 9h ou 9h30, com horas de 0 a 23 e minutos de 0 a 59."
    )
    tasks.create.assert_not_awaited()
    if reply_fails:
        assert "Falha ao processar atualização ou job (NetworkError)." in caplog.text
        assert "synthetic validation reply failure" not in caplog.text
    if not guided:
        await dispatch(application, 3, "Homologação às 15h")
        tasks.create.assert_not_awaited()

    await dispatch(application, 4, f"{prefix}Homologação às 15h")
    tasks.create.assert_awaited_once_with(
        "51", 63, 4, "Homologação", datetime(2026, 12, 4, 18, tzinfo=UTC)
    )
    assert "Lembrete registrado" in replies[-1]["text"]


@pytest.mark.asyncio
async def test_new_command_replaces_conversation_and_group_never_uses_storage(bot):
    application, tasks, replies = bot
    await dispatch(application, 1, "/add")
    await dispatch(application, 2, "/lembrar")
    await dispatch(application, 3, "/cancelar")
    await dispatch(application, 4, "Texto solto")
    await dispatch(application, 5, "/add tarefa pessoal", private=False)
    await dispatch(application, 6, "/listar", private=False)
    await dispatch(application, 7, "/remover 42", private=False)
    assert all("conversa privada" in reply["text"] for reply in replies[-3:])
    tasks.create.assert_not_awaited()
    tasks.list_page.assert_not_awaited()
    tasks.remove.assert_not_awaited()
    await dispatch(application, 8, "/add tarefa válida", owner=52)
    tasks.create.assert_awaited_once_with("52", 63, 8, "tarefa válida")


@pytest.mark.asyncio
async def test_page_and_mutations_use_same_stable_reference(bot):
    application, tasks, replies = bot
    task = Task(
        UUID(int=1),
        42,
        "51",
        63,
        "Relatório <*texto*>",
        NOW,
        "pendente",
        DeliveryState.PENDING,
        0,
        None,
    )
    tasks.list_page.return_value = ([task], True)
    tasks.edit.return_value = True
    tasks.complete.return_value = True
    tasks.remove.return_value = True
    await dispatch(application, 1, "/listar 2")
    assert "42. ⏳ Relatório <*texto*>" in replies[-1]["text"]
    assert "12:00 (programado)" in replies[-1]["text"]
    assert "Próxima: /listar 3" in replies[-1]["text"]
    await dispatch(application, 2, "/editar 42 --sem-lembrete")
    await dispatch(application, 3, "/concluir 42")
    await dispatch(application, 4, "/remover 42")
    tasks.list_page.assert_awaited_once_with("51", 2)
    tasks.edit.assert_awaited_once_with(
        "51", 42, 63, description=None, reminder=None, cancel_reminder=True
    )
    tasks.complete.assert_awaited_once_with("51", 42)
    tasks.remove.assert_awaited_once_with("51", 42)
    assert "removida" in replies[-1]["text"]


@pytest.mark.asyncio
async def test_startup_registers_one_periodic_job_and_closes_client(telegram_api, monkeypatch):
    def postgres_api(request):
        assert request.url.path == "/rest/v1/tasks"
        return httpx.Response(200, json=[])

    closed = False

    @asynccontextmanager
    async def local_client(settings):
        nonlocal closed
        async with connect(settings, httpx.MockTransport(postgres_api)) as client:
            yield client
        closed = True

    monkeypatch.setattr("main.connect", local_client)
    application = build_application(SETTINGS)
    async with application:
        await application.post_init(application)
        jobs = application.job_queue.jobs()
        assert len(jobs) == 1
        assert jobs[0].name == "process-reminders"
        assert jobs[0].job.trigger.interval.total_seconds() == 15
    await application.post_shutdown(application)
    assert closed


def test_application_refuses_to_start_without_job_queue(monkeypatch):
    from telegram.ext import Application

    monkeypatch.setattr(Application, "job_queue", property(lambda _: None))
    with pytest.raises(RuntimeError, match="job-queue"):
        build_application(SETTINGS)
