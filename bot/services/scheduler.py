import logging
from datetime import datetime
from telegram.ext import Application, JobQueue
from bot.services.task_service import TaskService

logger = logging.getLogger(__name__)

class ReminderScheduler:
    @staticmethod
    async def send_reminder(context):
        job = context.job
        chat_id = job.chat_id
        task_id = job.data["task_id"]
        description = job.data["description"]

        logger.info(f"Disparando lembrete {task_id} para chat {chat_id}")

        task = TaskService.get_task_by_id(task_id, str(chat_id))
        if task and task.status == "pendente":
            try:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=f"⏰ *Lembrete:* {description}",
                    parse_mode='Markdown'
                )
                logger.info(f"Lembrete enviado: {task_id}")
            except Exception as e:
                logger.error(f"Falha ao enviar lembrete {task_id}: {e}")
        else:
            logger.info(f"Tarefa {task_id} não encontrada ou já concluída. Lembrete ignorado.")

    @staticmethod
    def schedule_reminder(application: Application, chat_id: int, task_id: str, description: str, run_at: datetime):
        job_queue: JobQueue = application.job_queue
        if job_queue is None:
            logger.error("JobQueue não inicializado. Lembrete não será agendado.")
            return

        job = job_queue.run_once(
            ReminderScheduler.send_reminder,
            when=run_at,
            chat_id=chat_id,
            data={"task_id": task_id, "description": description},
            name=f"{chat_id}_{task_id}"
        )
        logger.info(f"Lembrete agendado: {task_id} para {run_at} (job id: {job.id})")