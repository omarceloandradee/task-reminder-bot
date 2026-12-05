from telegram import Update
from telegram.ext import ContextTypes


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "Olá! Eu sou o Task Reminder Bot. Gerencie suas tarefas em conversa privada.\n\n"
            "/add — adiciona uma tarefa\n"
            "/listar — mostra as tarefas e seus números\n"
            "/lembrar — cria uma tarefa com lembrete\n"
            "/concluir — marca uma tarefa como concluída\n"
            "/editar — altera uma tarefa ou seu lembrete\n"
            "/remover — remove uma tarefa\n"
            "/cancelar — cancela a operação em andamento\n\n"
            "Experimente /lembrar Estudar daqui 2 horas."
        )
