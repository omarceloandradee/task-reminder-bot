from telegram import LinkPreviewOptions, Update
from telegram.error import NetworkError
from telegram.ext import ContextTypes, ConversationHandler

from bot.handlers.common import Request
from bot.models.task import InputError

REMINDER_TEXT = 2


async def reminder_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    if context.args:
        return await _create_reminder(request, " ".join(context.args), ConversationHandler.END)

    await request.message.reply_text(
        "⏰ O que você quer lembrar e quando?\n\n"
        "Exemplos:\n"
        "Ligar para cliente às 15h\n"
        "Reunião amanhã às 09:30\n"
        "Estudar daqui 2 horas\n\n"
        "/cancelar encerra a operação."
    )
    return REMINDER_TEXT


async def reminder_text_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    return await _create_reminder(request, request.message.text or "", REMINDER_TEXT)


async def _create_reminder(request: Request, text: str, on_invalid: int) -> int:
    try:
        reminder = request.services.parser.parse(text)
    except InputError as exc:
        try:
            await request.message.reply_text(str(exc))
        except NetworkError as delivery_error:
            # Keep the validation message available to the application's error handler.
            raise exc from delivery_error
        return on_invalid

    created = await request.services.tasks.create(
        request.owner,
        request.chat,
        request.message.message_id,
        reminder.description,
        reminder.due_at,
    )
    reply = "Esta mensagem já foi processada."
    if created:
        local = reminder.due_at.astimezone(request.services.parser.timezone)
        reply = f"📅 Lembrete registrado para {local:%d/%m/%Y às %H:%M}: {reminder.description}"
    await request.message.reply_text(
        reply, link_preview_options=LinkPreviewOptions(is_disabled=True)
    )
    return ConversationHandler.END
