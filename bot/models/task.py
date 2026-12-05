from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

MAX_DESCRIPTION = 500


class InputError(ValueError):
    """A message that can be presented to the user."""


def validate_description(text: str) -> str:
    description = " ".join(text.split())
    if not 1 <= len(description) <= MAX_DESCRIPTION or "\x00" in description:
        raise InputError(f"A descrição deve ter entre 1 e {MAX_DESCRIPTION} caracteres válidos.")
    return description


class DeliveryState(StrEnum):
    NONE = "none"
    LEGACY = "legacy"
    PENDING = "pending"
    RESERVED = "reserved"
    SENT = "sent"
    FAILED = "failed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class Task:
    id: UUID
    reference: int
    owner_id: str
    chat_id: int | None
    description: str
    due_at: datetime | None
    status: str
    delivery: DeliveryState
    attempts: int
    reservation: UUID | None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Task":
        return cls(
            id=UUID(row["id"]),
            reference=row["reference"],
            owner_id=row["user_id"],
            chat_id=row["chat_id"],
            description=row["descricao"],
            due_at=datetime.fromisoformat(row["data_hora"]) if row["data_hora"] else None,
            status=row["status"],
            delivery=DeliveryState(row["delivery_state"]),
            attempts=row["attempts"],
            reservation=UUID(row["reservation_token"]) if row["reservation_token"] else None,
        )
