import json

import httpx
import pytest

from bot.services.supabase import connect
from bot.services.task_service import RepositoryError, TaskService
from config import Settings

SETTINGS = Settings("123:fake", "http://127.0.0.1:54321", "fake-backend")


@pytest.mark.asyncio
async def test_creation_and_mutations_send_scoped_requests():
    observed = []

    def transport(request: httpx.Request) -> httpx.Response:
        observed.append(request)
        if request.url.path.endswith("/complete_task"):
            return httpx.Response(200, json=True)
        if request.method == "POST" and len(observed) == 2:
            return httpx.Response(201, json=[])
        if request.method == "GET":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=[{"id": "mock"}])

    async with connect(SETTINGS, httpx.MockTransport(transport)) as client:
        tasks = TaskService(client)
        assert await tasks.create("51", 63, 74, "Tarefa")
        assert not await tasks.create("51", 63, 74, "Tarefa")
        assert await tasks.list_page("51", 2) == ([], False)
        assert await tasks.complete("51", 4)
        assert await tasks.edit("51", 4, 63, description="Revisada")
        assert await tasks.remove("51", 4)
    create, _, listing, complete, edit, remove = observed
    assert create.headers["apikey"] == SETTINGS.supabase_key
    assert create.url.path == "/rest/v1/tasks"
    assert create.url.params["on_conflict"] == "source_chat_id,source_message_id"
    assert "resolution=ignore-duplicates" in create.headers["prefer"]
    body = json.loads(create.content)
    assert (
        body["user_id"],
        body["chat_id"],
        body["source_chat_id"],
        body["source_message_id"],
    ) == ("51", 63, 63, 74)
    assert listing.url.params["user_id"] == "eq.51"
    assert listing.url.params["order"] == "reference.desc"
    assert listing.url.params["offset"] == "5"
    assert listing.url.params["limit"] == "6"
    assert json.loads(complete.content) == {"p_owner": "51", "p_reference": 4}
    for mutation in (edit, remove):
        assert mutation.url.params["user_id"] == "eq.51"
        assert mutation.url.params["reference"] == "eq.4"
        assert mutation.url.params["deleted_at"] == "is.null"
    assert json.loads(remove.content)["descricao"] == ""


@pytest.mark.asyncio
async def test_repository_error_omits_service_response():
    def transport(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            500,
            json={
                "message": "sensitive payload",
                "code": "XX000",
                "details": None,
                "hint": None,
            },
        )

    async with connect(SETTINGS, httpx.MockTransport(transport)) as client:
        with pytest.raises(RepositoryError) as error:
            await TaskService(client).list_page("51", 1)
    assert "sensitive payload" not in str(error.value)
    assert error.value.__suppress_context__
