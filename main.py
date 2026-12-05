import logging
from contextlib import AsyncExitStack

from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.handlers import reminders, tasks
from bot.handlers.common import Services, cancel_operation, private_chat_only
from bot.handlers.start import start
from bot.models.task import InputError
from bot.services.parser import TimeParser
from bot.services.scheduler import ReminderScheduler
from bot.services.supabase import connect
from bot.services.task_service import RepositoryError, TaskService
from bot.utils.logger import setup_logging
from config import Settings

logger = logging.getLogger(__name__)
COMMANDS = {
    "start": "Inicia o bot",
    "add": "Adiciona tarefa",
    "listar": "Lista tarefas",
    "remover": "Remove tarefa",
    "lembrar": "Cria lembrete",
    "concluir": "Conclui tarefa",
    "editar": "Edita tarefa ou lembrete",
    "cancelar": "Cancela a operação atual",
}


async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    error = context.error
    cause = error.__cause__ if isinstance(error, InputError) else None
    logger.error("Falha ao processar atualização ou job (%s).", type(cause or error).__name__)
    if isinstance(update, Update) and update.message and update.effective_chat:
        if update.effective_chat.type == "private":
            if isinstance(error, InputError):
                text = str(error)
            elif isinstance(error, RepositoryError):
                text = "Não foi possível acessar as tarefas. Tente novamente em instantes."
            else:
                text = "Não foi possível concluir a operação. Confira /listar antes de tentar novamente."
            try:
                await update.message.reply_text(text)
            except Exception:
                logger.warning("Falha ao enviar a mensagem de erro.")


def register_handlers(application: Application) -> None:
    new_message = filters.UpdateType.MESSAGE
    private = new_message & filters.ChatType.PRIVATE
    plain_text = private & filters.TEXT & ~filters.COMMAND
    application.add_handler(CommandHandler("start", start, filters=new_message))
    application.add_handler(CommandHandler("listar", tasks.list_tasks, filters=private))
    application.add_handler(
        ConversationHandler(
            entry_points=[
                CommandHandler("add", tasks.add_conversation_entry, filters=private),
                CommandHandler("remover", tasks.remove_conversation_entry, filters=private),
                CommandHandler("lembrar", reminders.reminder_conversation_entry, filters=private),
                CommandHandler("concluir", tasks.complete_conversation_entry, filters=private),
                CommandHandler("editar", tasks.edit_conversation_entry, filters=private),
            ],
            states={
                tasks.ADD_DESC: [MessageHandler(plain_text, tasks.add_description_received)],
                tasks.REMOVE_REF: [MessageHandler(plain_text, tasks.remove_reference_received)],
                reminders.REMINDER_TEXT: [
                    MessageHandler(plain_text, reminders.reminder_text_received)
                ],
                tasks.COMPLETE_REF: [MessageHandler(plain_text, tasks.complete_reference_received)],
                tasks.EDIT_TASK: [MessageHandler(plain_text, tasks.edit_text_received)],
            },
            fallbacks=[CommandHandler("cancelar", cancel_operation, filters=private)],
            allow_reentry=True,
        )
    )
    application.add_handler(CommandHandler("cancelar", cancel_operation, filters=private))
    application.add_handler(
        CommandHandler(
            set(COMMANDS) - {"start"},
            private_chat_only,
            filters=new_message & ~filters.ChatType.PRIVATE,
        ),
    )
    application.add_error_handler(handle_error)


def build_application(settings: Settings) -> Application:
    resources = AsyncExitStack()

    async def post_init(application: Application) -> None:
        queue = application.job_queue
        if queue is None:
            raise RuntimeError("JobQueue indisponível.")
        try:
            client = await resources.enter_async_context(connect(settings))
            task_service = TaskService(client)
            await task_service.check_schema()
            application.bot_data["services"] = Services(task_service, TimeParser(settings.timezone))
            scheduler = ReminderScheduler(task_service, settings)
            await application.bot.set_my_commands(
                [BotCommand(name, description) for name, description in COMMANDS.items()]
            )

            async def process_reminders(context: ContextTypes.DEFAULT_TYPE) -> None:
                await scheduler.process(context.bot)

            queue.run_repeating(
                process_reminders,
                interval=settings.interval_seconds,
                first=1,
                name="process-reminders",
                job_kwargs={"max_instances": 1, "coalesce": True},
            )
        except BaseException:
            await resources.aclose()
            raise
        logger.info("Bot inicializado.")

    async def post_shutdown(application: Application) -> None:
        await resources.aclose()

    application = (
        ApplicationBuilder()
        .token(settings.telegram_token)
        .concurrent_updates(False)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    if application.job_queue is None:
        raise RuntimeError("Instale as dependências com o extra job-queue.")
    register_handlers(application)
    return application


def main() -> int:
    setup_logging()
    try:
        settings = Settings.from_env()
    except ValueError as exc:
        logger.error("%s", exc)
        return 1

    try:
        build_application(settings).run_polling(allowed_updates=["message"])
    except Exception as exc:
        logger.error(
            "Não foi possível executar o bot (%s). Verifique a configuração e o banco.",
            type(exc).__name__,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
