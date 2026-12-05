import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from math import ceil

from telegram import Bot
from telegram.error import BadRequest, NetworkError, RetryAfter, TelegramError

from bot.models.task import Task
from bot.services.parser import utc_now
from bot.services.task_service import RepositoryError, TaskService
from config import Settings

logger = logging.getLogger(__name__)
BATCH_SIZE = 20


class ReminderScheduler:
    def __init__(
        self, tasks: TaskService, settings: Settings, clock: Callable[[], datetime] = utc_now
    ):
        self.tasks = tasks
        self.grace_seconds = int(settings.grace.total_seconds())
        self.max_attempts = settings.max_attempts
        self.clock = clock
        self.cooldown_until: datetime | None = None

    async def process(self, bot: Bot) -> None:
        try:
            await self.tasks.sweep(self.grace_seconds, self.max_attempts)
            if self.cooldown_until and self.clock() < self.cooldown_until:
                return
            for _ in range(BATCH_SIZE):
                async with self.tasks.delivery_lock:
                    task = await self.tasks.claim(self.grace_seconds, self.max_attempts)
                    if not task or await self._deliver(bot, task):
                        return
        except RepositoryError:
            logger.warning("Ciclo de lembretes interrompido por falha na persistência.")

    async def _deliver(self, bot: Bot, task: Task) -> bool:
        if task.chat_id is None:
            raise ValueError("Reserved reminder has no destination.")
        error: str
        delay: int | None = None
        rate_limited = False
        try:
            async with asyncio.timeout(25):
                message = await bot.send_message(
                    chat_id=task.chat_id, text=f"⏰ Lembrete: {task.description}"
                )
        except RetryAfter as exc:
            error = "telegram_rate_limit"
            retry_after = exc.retry_after
            delay = max(
                1,
                ceil(
                    retry_after.total_seconds()
                    if isinstance(retry_after, timedelta)
                    else retry_after
                ),
            )
            self.cooldown_until = self.clock() + timedelta(seconds=delay)
            rate_limited = True
        except BadRequest:
            # BadRequest subclasses NetworkError in python-telegram-bot.
            error = "telegram_rejected"
        except (NetworkError, TimeoutError):
            error = "telegram_network"
            delay = 15 * 2 ** (task.attempts - 1)
        except TelegramError:
            error = "telegram_rejected"
        else:
            if await self.tasks.finish(task, message_id=message.message_id):
                logger.info("Lembrete entregue.")
            else:
                logger.warning("Confirmação de entrega rejeitada por reserva expirada.")
            return False

        retry = delay if task.attempts < self.max_attempts else None
        if not await self.tasks.finish(task, error=error, retry_seconds=retry):
            logger.warning("Falha de entrega não registrada por reserva expirada.")
        else:
            logger.warning("Falha tratada na entrega (%s).", error)
        return rate_limited
