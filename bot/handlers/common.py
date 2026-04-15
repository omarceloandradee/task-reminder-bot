from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

async def cancel_operation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🚫 Operação cancelada.")
    return ConversationHandler.END