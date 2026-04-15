from datetime import datetime
from typing import Optional, Dict, Any
import uuid

class Task:
    def __init__(
        self,
        user_id: str,
        descricao: str,
        data_hora: Optional[datetime] = None,
        status: str = "pendente",
        id: Optional[str] = None
    ):
        self.id = id or str(uuid.uuid4())
        self.user_id = user_id
        self.descricao = descricao
        self.data_hora = data_hora
        self.status = status

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "descricao": self.descricao,
            "data_hora": self.data_hora.isoformat() if self.data_hora else None,
            "status": self.status
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Task':
        return cls(
            id=data.get("id"),
            user_id=data["user_id"],
            descricao=data["descricao"],
            data_hora=datetime.fromisoformat(data["data_hora"]) if data.get("data_hora") else None,
            status=data.get("status", "pendente")
        )