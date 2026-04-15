import asyncio
import sys
import logging

from telegram import BotCommand
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters
)

from config import TELEGRAM_BOT_TOKEN
from bot.handlers.start import start
from bot.handlers.tasks import (
    add_conversation_entry,
    add_description_received,
    list_tasks,
    remove_conversation_entry,
    remove_number_received,
    ADD_DESC,
    REMOVE_NUM
)
from bot.handlers.reminders import (
    reminder_conversation_entry,
    reminder_text_received,
    REMINDER_TEXT
)
from bot.handlers.common import cancel_operation
from bot.utils.logger import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

async def post_init(application):
    commands = [
        BotCommand("start", "🚀 Inicia o bot"),
        BotCommand("add", "📝 Adiciona tarefa"),
        BotCommand("listar", "📋 Lista tarefas"),
        BotCommand("remover", "🗑️ Remove tarefa"),
        BotCommand("lembrar", "⏰ Cria lembrete"),
        BotCommand("cancelar", "🚫 Cancela operação atual")
    ]
    await application.bot.set_my_commands(commands)
    logger.info("Comandos do bot registrados.")

def main():
    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).post_init(post_init).build()

    # Comandos simples
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("listar", list_tasks))

    # Conversa para /add
    add_conv = ConversationHandler(
        entry_points=[CommandHandler("add", add_conversation_entry)],
        states={
            ADD_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_description_received)],
        },
        fallbacks=[CommandHandler("cancelar", cancel_operation)],
    )
    application.add_handler(add_conv)

    # Conversa para /lembrar
    reminder_conv = ConversationHandler(
        entry_points=[CommandHandler("lembrar", reminder_conversation_entry)],
        states={
            REMINDER_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, reminder_text_received)],
        },
        fallbacks=[CommandHandler("cancelar", cancel_operation)],
    )
    application.add_handler(reminder_conv)

    # Conversa para /remover
    remove_conv = ConversationHandler(
        entry_points=[CommandHandler("remover", remove_conversation_entry)],
        states={
            REMOVE_NUM: [MessageHandler(filters.TEXT & ~filters.COMMAND, remove_number_received)],
        },
        fallbacks=[CommandHandler("cancelar", cancel_operation)],
    )
    application.add_handler(remove_conv)

    logger.info("Bot iniciado. Pressione Ctrl+C para parar.")
    application.run_polling(poll_interval=0.5)

if __name__ == '__main__':
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    main()