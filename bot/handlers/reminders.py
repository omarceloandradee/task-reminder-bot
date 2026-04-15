import logging
from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.models.task import Task
from bot.services.task_service import TaskService
from bot.services.parser import TimeParser
from bot.services.scheduler import ReminderScheduler

logger = logging.getLogger(__name__)

REMINDER_TEXT = 1

async def _process_reminder_text(user_id: str, chat_id: int, text: str, context: ContextTypes.DEFAULT_TYPE):
    """Lógica comum para processar o texto do lembrete e agendar."""
    description, target_time = TimeParser.parse(text)
    if not target_time:
        return None, "🤔 Não entendi a data/hora. Tente algo como 'às 15h', 'amanhã às 10h' ou 'daqui 2 horas'."

    new_task = Task(user_id=user_id, descricao=description, data_hora=target_time)
    try:
        saved_task = TaskService.add_task(new_task)
        ReminderScheduler.schedule_reminder(
            context.application,
            chat_id,
            saved_task.id,
            saved_task.descricao,
            target_time
        )
        formatted = target_time.strftime("%d/%m/%Y às %H:%M")
        return saved_task, formatted
    except Exception as e:
        logger.error(f"Erro ao processar lembrete: {e}", exc_info=True)
        raise

async def reminder_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Entrada do /lembrar. Se houver argumentos, processa direto."""
    if context.args:
        return await _reminder_direct(update, context)

    await update.message.reply_text(
        "⏰ *Novo Lembrete*\n\n"
        "Me diga o que e quando você quer lembrar.\n"
        "Exemplos:\n"
        "`Ligar para cliente às 15h`\n"
        "`Reunião amanhã às 09:30`\n"
        "`Estudar daqui 2 horas`\n\n"
        "/cancelar para abortar.",
        parse_mode='Markdown'
    )
    return REMINDER_TEXT

async def _reminder_direct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    chat_id = update.effective_chat.id
    full_text = ' '.join(context.args).strip()

    if not full_text:
        return await reminder_conversation_entry(update, context)

    try:
        saved_task, formatted_time = await _process_reminder_text(user_id, chat_id, full_text, context)
        await update.message.reply_text(
            f"📅 Tudo bem! Vou te lembrar de *{saved_task.descricao}* em {formatted_time}.",
            parse_mode='Markdown'
        )
    except Exception:
        await update.message.reply_text("❌ Ops! Tive um problema ao criar o lembrete.")

    return ConversationHandler.END

async def reminder_text_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    chat_id = update.effective_chat.id
    text = update.message.text.strip()

    result = await _process_reminder_text(user_id, chat_id, text, context)
    if isinstance(result, tuple):
        saved_task, formatted_time = result
        await update.message.reply_text(
            f"📅 Tudo bem! Vou te lembrar de *{saved_task.descricao}* em {formatted_time}.",
            parse_mode='Markdown'
        )
        return ConversationHandler.END
    else:
        # result é a mensagem de erro
        await update.message.reply_text(result)
        return REMINDER_TEXT