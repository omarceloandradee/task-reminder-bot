from telegram import Update
from telegram.ext import ContextTypes

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_name = update.effective_user.first_name
    welcome = (
        f"Olá, {user_name}! 👋\n\n"
        "Eu sou o *TaskReminderBot*, seu assistente pessoal de tarefas.\n\n"
        "Aqui estão os comandos que você pode usar:\n"
        "📝 `/add` - Adiciona uma nova tarefa simples\n"
        "📋 `/listar` - Mostra todas as suas tarefas\n"
        "🗑️ `/remover` - Remove uma tarefa pelo número\n"
        "⏰ `/lembrar` - Cria um lembrete usando linguagem natural\n\n"
        "Exemplos de `/lembrar`:\n"
        "`/lembrar Ligar para cliente às 15h`\n"
        "`/lembrar Reunião amanhã às 09:30`\n"
        "`/lembrar Estudar daqui 2 horas`\n\n"
        "Vamos começar?"
    )
    await update.message.reply_text(welcome, parse_mode='Markdown')