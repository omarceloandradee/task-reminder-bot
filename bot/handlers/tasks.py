from typing import Literal

from telegram import LinkPreviewOptions, Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.handlers.common import Request
from bot.models.task import DeliveryState, InputError, validate_description
from bot.services.task_service import MAX_REFERENCE

ADD_DESC = 1
REMOVE_REF = 3
COMPLETE_REF = 4
EDIT_TASK = 5
MAX_PAGE = 100_000
DELIVERY_LABELS = {
    DeliveryState.LEGACY: "entrega anterior desconhecida",
    DeliveryState.PENDING: "programado",
    DeliveryState.RESERVED: "em processamento",
    DeliveryState.SENT: "entregue",
    DeliveryState.FAILED: "falhou",
    DeliveryState.EXPIRED: "expirado",
    DeliveryState.CANCELLED: "cancelado",
}
EDIT_HELP = (
    "Informe o número da tarefa e a alteração, por exemplo:\n"
    "/editar 42 Revisar o relatório\n"
    "/editar 42 --lembrete Revisar o relatório amanhã às 09:30\n"
    "/editar 42 --sem-lembrete"
)


def positive_number(raw: str, maximum: int) -> int:
    if len(raw) <= len(str(maximum)) and raw.isascii() and raw.isdecimal():
        if 1 <= (number := int(raw)) <= maximum:
            return number
    raise InputError("Informe um número válido.")


async def add_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    if context.args:
        return await _add(request, " ".join(context.args), ConversationHandler.END)
    await request.message.reply_text("📝 Digite a descrição da tarefa ou /cancelar.")
    return ADD_DESC


async def add_description_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    return await _add(request, request.message.text or "", ADD_DESC)


async def _add(request: Request, text: str, on_invalid: int) -> int:
    try:
        description = validate_description(text)
    except InputError as exc:
        await request.message.reply_text(str(exc))
        return on_invalid
    created = await request.services.tasks.create(
        request.owner, request.chat, request.message.message_id, description
    )
    await request.message.reply_text(
        "✅ Tarefa adicionada." if created else "Esta mensagem já foi processada."
    )
    return ConversationHandler.END


async def list_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    request = Request.from_update(update, context)
    try:
        page = positive_number(" ".join(context.args or ["1"]), MAX_PAGE)
    except InputError:
        await request.message.reply_text("Use /listar <página> com um número válido.")
        return

    tasks, has_next = await request.services.tasks.list_page(request.owner, page)
    if not tasks:
        await request.message.reply_text(
            "📭 Você não tem tarefas cadastradas." if page == 1 else "Página vazia. Use /listar."
        )
        return

    lines = [f"📋 Suas tarefas · página {page}"]
    for task in tasks:
        status = "✅" if task.status == "concluida" else "⏳"
        description = " ".join(task.description.split())
        if len(description) > 180:
            description = description[:179] + "…"
        line = f"{task.reference}. {status} {description}"
        if task.due_at:
            local = task.due_at.astimezone(request.services.parser.timezone)
            line += f" · {local:%d/%m/%Y %H:%M} ({DELIVERY_LABELS[task.delivery]})"
        elif task.delivery == DeliveryState.CANCELLED:
            line += " · lembrete cancelado"
        lines.append(line)

    links = []
    if page > 1:
        links.append(f"Anterior: /listar {page - 1}")
    if has_next and page < MAX_PAGE:
        links.append(f"Próxima: /listar {page + 1}")
    lines.extend(["", "Use o número com /concluir, /editar ou /remover.", *links])
    await request.message.reply_text(
        "\n".join(lines), link_preview_options=LinkPreviewOptions(is_disabled=True)
    )


async def remove_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _reference_entry(update, context, "remover", REMOVE_REF)


async def complete_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _reference_entry(update, context, "concluir", COMPLETE_REF)


async def _reference_entry(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    action: Literal["remover", "concluir"],
    state: int,
) -> int:
    request = Request.from_update(update, context)
    if context.args:
        return await _apply_reference(
            request, " ".join(context.args), action, ConversationHandler.END
        )
    await request.message.reply_text(
        f"Digite o número da tarefa para {action}. Consulte /listar ou use /cancelar."
    )
    return state


async def remove_reference_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    return await _apply_reference(request, request.message.text or "", "remover", REMOVE_REF)


async def complete_reference_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    return await _apply_reference(request, request.message.text or "", "concluir", COMPLETE_REF)


async def _apply_reference(
    request: Request, text: str, action: Literal["remover", "concluir"], on_invalid: int
) -> int:
    try:
        reference = positive_number(text.strip(), MAX_REFERENCE)
    except InputError as exc:
        await request.message.reply_text(f"{exc} Consulte /listar.")
        return on_invalid

    tasks = request.services.tasks
    if action == "remover":
        changed = await tasks.remove(request.owner, reference)
        reply = "🗑️ Tarefa removida."
    else:
        changed = await tasks.complete(request.owner, reference)
        reply = "✅ Tarefa concluída."
    await request.message.reply_text(reply if changed else "Tarefa indisponível. Consulte /listar.")
    return ConversationHandler.END if changed else on_invalid


async def edit_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    if context.args:
        return await _edit(request, " ".join(context.args), ConversationHandler.END)
    await request.message.reply_text(
        f"{EDIT_HELP}\n\nEnvie o número e a alteração ou use /cancelar."
    )
    return EDIT_TASK


async def edit_text_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    request = Request.from_update(update, context)
    return await _edit(request, request.message.text or "", EDIT_TASK)


async def _edit(request: Request, text: str, on_invalid: int) -> int:
    try:
        parts = text.split(maxsplit=1)
        if len(parts) != 2:
            raise InputError(EDIT_HELP)
        reference = positive_number(parts[0], MAX_REFERENCE)
        value = parts[1].strip()
        mode, _, phrase = value.partition(" ")
        cancelled = value == "--sem-lembrete"
        reminder = None
        description = None
        if mode == "--lembrete":
            reminder = request.services.parser.parse(phrase)
        elif not cancelled:
            if value.startswith("--"):
                raise InputError(EDIT_HELP)
            description = validate_description(value)
    except InputError as exc:
        await request.message.reply_text(str(exc))
        return on_invalid

    changed = await request.services.tasks.edit(
        request.owner,
        reference,
        request.chat,
        description=description,
        reminder=reminder,
        cancel_reminder=cancelled,
    )
    if not changed:
        await request.message.reply_text(
            "Tarefa indisponível para essa alteração. Lembretes exigem tarefas pendentes."
        )
        return on_invalid
    await request.message.reply_text("✅ Tarefa atualizada.")
    return ConversationHandler.END
