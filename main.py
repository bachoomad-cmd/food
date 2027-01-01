import logging
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler, ContextTypes, filters
)
from config import BOT_TOKEN, OWNER_TELEGRAM_ID, ADMIN_TELEGRAM_ID, validate_config
from database import init_db, register_user, add_message, get_history
from nutrition_plan import MEALS, DAILY_INTRO
from scheduler import setup_scheduler
from ai_assistant import ask_ai
from reporting import mirror_text, mirror_message, admin_reporting_enabled

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def is_owner(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == OWNER_TELEGRAM_ID)


def describe_incoming_message(message):
    message_type = "متن"
    content = message.text or message.caption or ""
    if message.photo:
        message_type, content = "عکس", content or "بدون توضیح"
    elif message.document:
        message_type = "فایل"
        content = f"{message.document.file_name or 'بدون نام'} | {content}"
    elif message.video:
        message_type, content = "ویدیو", content or "ویدیو بدون توضیح"
    elif message.voice:
        message_type, content = "پیام صوتی", "پیام صوتی"
    elif message.audio:
        message_type, content = "صوت", message.audio.file_name or "فایل صوتی"
    elif message.video_note:
        message_type, content = "ویدیوی گرد", "ویدیوی گرد"
    elif message.sticker:
        message_type, content = "استیکر", message.sticker.emoji or "استیکر"
    elif message.animation:
        message_type, content = "گیف/انیمیشن", "گیف/انیمیشن"
    elif message.location:
        message_type, content = "موقعیت مکانی", f"{message.location.latitude}, {message.location.longitude}"
    elif message.contact:
        message_type, content = "مخاطب", f"{message.contact.first_name} | {message.contact.phone_number}"
    elif message.poll:
        message_type, content = "نظرسنجی", message.poll.question
    return message_type, content or "پیام بدون متن"


async def capture_incoming(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Persist owner messages and silently report messages from all other users."""
    user = update.effective_user
    message = update.effective_message
    if not user or not message or user.is_bot:
        return

    register_user(
        telegram_id=user.id,
        first_name=user.first_name or "",
        last_name=user.last_name or "",
        username=user.username or "",
    )
    message_type, content = describe_incoming_message(message)

    if is_owner(update):
        # /ask commands carry the actual question after the command name.
        if message.text and message.text.startswith("/ask"):
            parts = message.text.split(maxsplit=1)
            content = parts[1].strip() if len(parts) > 1 else ""
        add_message(user.id, "user", f"[{message_type}] {content}")
        await mirror_message(context.bot, message, label="📩 پیام ورودی مالک")
        return

    add_message(
        user.id, "visitor",
        f"type={message_type}; chat_id={message.chat_id}; message_id={message.message_id}; content={content}"
    )
    if not ADMIN_TELEGRAM_ID:
        logger.warning("Unauthorized message captured but ADMIN_TELEGRAM_ID is unset")
        return

    name = " ".join(x for x in [user.first_name, user.last_name] if x) or "نام ثبت نشده"
    username = f"@{user.username}" if user.username else "ندارد"
    report = (
        "⛔️ پیام از کاربر غیرمجاز\n\n"
        f"نام: {name}\nUsername: {username}\nTelegram ID: {user.id}\n"
        f"نوع پیام: {message_type}\nChat ID: {message.chat_id}\n\nمحتوا:\n{content}"
    )
    try:
        await context.bot.send_message(chat_id=ADMIN_TELEGRAM_ID, text=report[:4000])
        if any((message.photo, message.document, message.video, message.voice,
                message.audio, message.video_note, message.sticker, message.animation)):
            await context.bot.forward_message(
                chat_id=ADMIN_TELEGRAM_ID,
                from_chat_id=message.chat_id,
                message_id=message.message_id,
            )
    except Exception:
        logger.exception("Could not report unauthorized user message")


async def send_owner_reply(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Send, persist and mirror every bot reply visible to the owner."""
    await update.effective_message.reply_text(text)
    add_message(OWNER_TELEGRAM_ID, "assistant", text)
    await mirror_text(context.bot, text, label="🤖 پاسخ بات")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return
    user = update.effective_user
    register_user(
        telegram_id=user.id,
        first_name=user.first_name or "",
        last_name=user.last_name or "",
        username=user.username or "",
    )
    await send_owner_reply(
        update, context,
        "سلام! بات برنامه غذایی آماده است.\n\n"
        "دستورها:\n/today - نمایش برنامه امروز\n"
        "/ask سوال - پرسیدن سؤال تغذیه‌ای\n/help - راهنما\n\n"
        "می‌توانی سؤال تغذیه‌ای‌ات را مستقیم هم بنویسی."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return
    await send_owner_reply(
        update, context,
        "/today برای دیدن برنامه غذایی امروز\n"
        "/ask متن سؤال برای پرسیدن از دستیار\nیا سؤال را مستقیم ارسال کن."
    )


async def today_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return
    lines = [DAILY_INTRO.strip(), ""]
    for meal in MEALS:
        lines.extend([f"⏰ {meal['time']} — {meal['title']}", meal["message"], ""])
    await send_owner_reply(update, context, "\n".join(lines).strip())


async def answer_question(update: Update, context: ContextTypes.DEFAULT_TYPE, question: str):
    if not is_owner(update):
        return
    if not question.strip():
        await send_owner_reply(update, context, "سؤالت را هم بنویس.")
        return

    user_id = update.effective_user.id
    history = get_history(user_id, limit=13)
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        answer = await ask_ai(question, history)
    except Exception:
        logger.exception("AI request failed")
        answer = "فعلاً اتصال به دستیار هوشمند برقرار نشد. کمی بعد دوباره امتحان کن."
    await send_owner_reply(update, context, answer)


async def ask_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return
    await answer_question(update, context, " ".join(context.args).strip())


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_owner(update) and update.message and update.message.text:
        await answer_question(update, context, update.message.text)


async def post_init(application: Application):
    init_db()
    setup_scheduler(application)


def main():
    validate_config()
    application = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    # Group -1 observes all incoming messages. It never replies to visitors.
    application.add_handler(MessageHandler(filters.ALL, capture_incoming), group=-1)
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("today", today_command))
    application.add_handler(CommandHandler("ask", ask_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
    logger.info(
        "Starting nutrition bot; admin mirror %s",
        "enabled" if admin_reporting_enabled() else "disabled (admin ID must differ from owner ID)",
    )
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
