from dataclasses import dataclass

from telegram import Message, Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.services.parser import TimeParser
from bot.services.task_service import TaskService


@dataclass(frozen=True)
class Services:
    tasks: TaskService
    parser: TimeParser


@dataclass(frozen=True)
class Request:
    message: Message
    owner: str
    chat: int
    services: Services

    @classmethod
    def from_update(cls, update: Update, context: ContextTypes.DEFAULT_TYPE) -> "Request":
        message, user, chat = update.message, update.effective_user, update.effective_chat
        if message is None or user is None or chat is None or chat.type != "private":
            raise ValueError("Expected a new message from a private conversation.")
        return cls(message, str(user.id), chat.id, context.bot_data["services"])


async def cancel_operation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message:
        await update.message.reply_text("🚫 Operação cancelada.")
    return ConversationHandler.END


async def private_chat_only(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text("Use este comando em uma conversa privada com o bot.")
