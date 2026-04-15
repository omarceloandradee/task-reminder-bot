import logging
from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.models.task import Task
from bot.services.task_service import TaskService

logger = logging.getLogger(__name__)

ADD_DESC = 1
REMOVE_NUM = 2

# --- Funções auxiliares internas ---

async def _create_and_save_task(user_id: str, description: str):
    new_task = Task(user_id=user_id, descricao=description)
    return TaskService.add_task(new_task)

async def _build_task_list_message(user_id: str) -> tuple[list[str], dict]:
    tasks = TaskService.get_tasks_by_user(user_id)
    if not tasks:
        return None, None

    lines = ["📋 *Suas Tarefas:*"]
    mapping = {}
    for i, task in enumerate(tasks, start=1):
        status_emoji = "✅" if task.status == "concluida" else "⏳"
        reminder_info = f" - ⏰ {task.data_hora.strftime('%d/%m %H:%M')}" if task.data_hora else ""
        lines.append(f"{i}. {status_emoji} {task.descricao}{reminder_info}")
        mapping[str(i)] = task.id
    return lines, mapping

# --- Handlers para /add ---

async def add_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ponto de entrada do comando /add. Se vier com argumentos, cria direto; senão inicia conversa."""
    if context.args:
        return await _add_task_direct(update, context)

    await update.message.reply_text(
        "📝 *Nova Tarefa*\n\n"
        "Digite a descrição da tarefa.\n"
        "Exemplo: `Estudar Python`\n\n"
        "/cancelar para abortar.",
        parse_mode='Markdown'
    )
    return ADD_DESC

async def _add_task_direct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    description = ' '.join(context.args).strip()
    if not description:
        await update.message.reply_text("❌ A descrição não pode estar vazia.")
        return ConversationHandler.END

    try:
        saved = await _create_and_save_task(user_id, description)
        await update.message.reply_text(f"✅ Tarefa adicionada: *{saved.descricao}*", parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Erro ao adicionar tarefa direta: {e}", exc_info=True)
        await update.message.reply_text("❌ Não foi possível adicionar a tarefa. Tente novamente.")
    return ConversationHandler.END

async def add_description_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    description = update.message.text.strip()
    if not description:
        await update.message.reply_text("❌ Descrição vazia. Tente novamente ou /cancelar.")
        return ADD_DESC

    try:
        saved = await _create_and_save_task(user_id, description)
        await update.message.reply_text(f"✅ Tarefa adicionada: *{saved.descricao}*", parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Erro ao adicionar tarefa via conversa: {e}", exc_info=True)
        await update.message.reply_text("❌ Erro ao salvar. Tente novamente mais tarde.")
    return ConversationHandler.END

# --- Handlers para /listar ---

async def list_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    lines, mapping = await _build_task_list_message(user_id)

    if not lines:
        await update.message.reply_text("📭 Você não tem tarefas cadastradas.")
        return

    context.user_data['task_mapping'] = mapping
    message = "\n".join(lines) + "\n\nPara remover, use `/remover <número>`"
    await update.message.reply_text(message, parse_mode='Markdown')

# --- Handlers para /remover ---

async def remove_conversation_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Entrada do /remover. Se já recebeu número, tenta remover direto."""
    if context.args:
        return await _remove_task_direct(update, context)

    user_id = str(update.effective_user.id)
    lines, mapping = await _build_task_list_message(user_id)

    if not lines:
        await update.message.reply_text("📭 Nenhuma tarefa para remover.")
        return ConversationHandler.END

    context.user_data['task_mapping'] = mapping
    lines.insert(0, "🗑️ *Qual tarefa deseja remover?*\n")
    lines.append("\nDigite apenas o *número* ou /cancelar.")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')
    return REMOVE_NUM

async def _remove_task_direct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    number_str = context.args[0]
    tasks = TaskService.get_tasks_by_user(user_id)
    mapping = {str(i): task.id for i, task in enumerate(tasks, start=1)}
    task_id = mapping.get(number_str)

    if not task_id:
        await update.message.reply_text("Número inválido. Use `/listar` para ver os números.")
        return ConversationHandler.END

    return await _delete_and_reply(update, user_id, task_id, number_str)

async def remove_number_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    number_str = update.message.text.strip()
    mapping = context.user_data.get('task_mapping', {})

    if not mapping:
        # Recarrega mapeamento se necessário
        _, mapping = await _build_task_list_message(user_id)
        context.user_data['task_mapping'] = mapping

    task_id = mapping.get(number_str)
    if not task_id:
        await update.message.reply_text("❌ Número inválido. Digite um número da lista ou /cancelar.")
        return REMOVE_NUM

    return await _delete_and_reply(update, user_id, task_id, number_str)

async def _delete_and_reply(update: Update, user_id: str, task_id: str, display_number: str):
    try:
        success = TaskService.delete_task(task_id, user_id)
        if success:
            await update.message.reply_text(f"🗑️ Tarefa {display_number} removida com sucesso!")
        else:
            await update.message.reply_text(f"❌ Não foi possível remover a tarefa {display_number}.")
    except Exception as e:
        logger.error(f"Erro ao remover tarefa {task_id}: {e}", exc_info=True)
        await update.message.reply_text("❌ Erro interno ao remover.")
    return ConversationHandler.END