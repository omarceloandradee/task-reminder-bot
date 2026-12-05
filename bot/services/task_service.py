import asyncio
from datetime import datetime
from typing import Any
from uuid import uuid4

from httpx import HTTPError
from postgrest import AsyncRequestBuilder
from postgrest.exceptions import APIError
from supabase import AsyncClient

from bot.models.task import DeliveryState, Task
from bot.services.parser import ParsedReminder, utc_now

PAGE_SIZE = 5
MAX_REFERENCE = 2**63 - 1
RESERVATION_SECONDS = 120
TASK_COLUMNS = (
    "id,reference,user_id,chat_id,descricao,data_hora,status,"
    "delivery_state,attempts,reservation_token"
)


class RepositoryError(RuntimeError):
    """The persistence layer is unavailable or returned an invalid response."""


async def execute(query: Any) -> Any:
    try:
        async with asyncio.timeout(12):
            return (await query.execute()).data
    except (APIError, HTTPError, TimeoutError) as exc:
        raise RepositoryError(f"Falha na persistência ({type(exc).__name__}).") from None


def task_from_row(row: dict[str, Any]) -> Task:
    try:
        return Task.from_row(row)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise RepositoryError("Registro de tarefa inválido.") from None


def reset_delivery(state: DeliveryState, next_attempt_at: str | None = None) -> dict[str, Any]:
    return {
        "delivery_state": state.value,
        "attempts": 0,
        "next_attempt_at": next_attempt_at,
        "reservation_token": None,
        "reservation_until": None,
        "sent_at": None,
        "telegram_message_id": None,
        "delivery_error": None,
    }


class TaskService:
    def __init__(self, client: AsyncClient):
        self.client = client
        # Serializes task mutations with sending within the supported single worker.
        self.delivery_lock = asyncio.Lock()

    def _table(self) -> AsyncRequestBuilder:
        return self.client.table("tasks")

    async def check_schema(self) -> None:
        await execute(self._table().select(TASK_COLUMNS).limit(0))

    async def create(
        self,
        owner: str,
        chat: int,
        message: int,
        description: str,
        due_at: datetime | None = None,
    ) -> bool:
        due = due_at.isoformat() if due_at else None
        values = {
            "id": str(uuid4()),
            "user_id": owner,
            "chat_id": chat,
            "source_chat_id": chat,
            "source_message_id": message,
            "descricao": description,
            "data_hora": due,
            "delivery_state": DeliveryState.PENDING if due else DeliveryState.NONE,
            "next_attempt_at": due,
        }
        rows = await execute(
            self._table().upsert(
                values,
                on_conflict="source_chat_id,source_message_id",
                ignore_duplicates=True,
                default_to_null=False,
            )
        )
        return bool(rows)

    async def list_page(self, owner: str, page: int) -> tuple[list[Task], bool]:
        start = (page - 1) * PAGE_SIZE
        rows = await execute(
            self._table()
            .select(TASK_COLUMNS)
            .eq("user_id", owner)
            .is_("deleted_at", "null")
            .order("reference", desc=True)
            .range(start, start + PAGE_SIZE)
        )
        return [task_from_row(row) for row in rows[:PAGE_SIZE]], len(rows) > PAGE_SIZE

    async def remove(self, owner: str, reference: int) -> bool:
        async with self.delivery_lock:
            return await self._update(
                owner,
                reference,
                {
                    "deleted_at": utc_now().isoformat(),
                    "descricao": "",
                    "data_hora": None,
                    **reset_delivery(DeliveryState.CANCELLED),
                },
            )

    async def complete(self, owner: str, reference: int) -> bool:
        async with self.delivery_lock:
            # A single statement changes both task status and any active schedule.
            rows = await execute(
                self.client.rpc("complete_task", {"p_owner": owner, "p_reference": reference})
            )
            return rows is True

    async def edit(
        self,
        owner: str,
        reference: int,
        chat: int,
        *,
        description: str | None = None,
        reminder: ParsedReminder | None = None,
        cancel_reminder: bool = False,
    ) -> bool:
        values: dict[str, Any]
        if reminder:
            due = reminder.due_at.isoformat()
            values = {
                "descricao": reminder.description,
                "chat_id": chat,
                "data_hora": due,
                **reset_delivery(DeliveryState.PENDING, due),
            }
        elif cancel_reminder:
            values = {"data_hora": None, **reset_delivery(DeliveryState.CANCELLED)}
        else:
            if description is None:
                raise ValueError("An edit requires a description or a schedule change.")
            values = {"descricao": description}
        async with self.delivery_lock:
            return await self._update(owner, reference, values, pending_only=reminder is not None)

    async def _update(
        self, owner: str, reference: int, values: dict[str, Any], *, pending_only: bool = False
    ) -> bool:
        query = (
            self._table()
            .update(values)
            .eq("user_id", owner)
            .eq("reference", reference)
            .is_("deleted_at", "null")
        )
        if pending_only:
            query = query.eq("status", "pendente")
        return bool(await execute(query))

    async def sweep(self, grace_seconds: int, max_attempts: int) -> None:
        await execute(
            self.client.rpc(
                "sweep_reminders",
                {"p_grace_seconds": grace_seconds, "p_max_attempts": max_attempts},
            )
        )

    async def claim(self, grace_seconds: int, max_attempts: int) -> Task | None:
        rows = await execute(
            self.client.rpc(
                "claim_reminder",
                {
                    "p_grace_seconds": grace_seconds,
                    "p_max_attempts": max_attempts,
                    "p_lease_seconds": RESERVATION_SECONDS,
                },
            )
        )
        return task_from_row(rows[0]) if rows else None

    async def finish(
        self,
        task: Task,
        *,
        message_id: int | None = None,
        error: str | None = None,
        retry_seconds: int | None = None,
    ) -> bool:
        if task.reservation is None:
            raise ValueError("The task has no reservation.")
        return (
            await execute(
                self.client.rpc(
                    "finish_reminder",
                    {
                        "p_id": str(task.id),
                        "p_token": str(task.reservation),
                        "p_message_id": message_id,
                        "p_error": error,
                        "p_retry_seconds": retry_seconds,
                    },
                )
            )
            is True
        )
