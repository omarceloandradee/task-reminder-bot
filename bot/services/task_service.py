import logging
from typing import List, Optional
from bot.services.supabase import supabase
from bot.models.task import Task

logger = logging.getLogger(__name__)

class TaskService:
    @staticmethod
    def add_task(task: Task) -> Task:
        try:
            response = supabase.table("tasks").insert(task.to_dict()).execute()
            if response.data:
                return Task.from_dict(response.data[0])
            raise Exception("Resposta sem dados do Supabase")
        except Exception as e:
            logger.error(f"Falha ao adicionar tarefa: {e}")
            raise

    @staticmethod
    def get_tasks_by_user(user_id: str) -> List[Task]:
        response = supabase.table("tasks").select("*").eq("user_id", user_id).execute()
        return [Task.from_dict(item) for item in response.data]

    @staticmethod
    def delete_task(task_id: str, user_id: str) -> bool:
        response = supabase.table("tasks").delete().eq("id", task_id).eq("user_id", user_id).execute()
        return len(response.data) > 0

    @staticmethod
    def get_task_by_id(task_id: str, user_id: str) -> Optional[Task]:
        response = supabase.table("tasks").select("*").eq("id", task_id).eq("user_id", user_id).execute()
        if response.data:
            return Task.from_dict(response.data[0])
        return None