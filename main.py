import logging
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler, ContextTypes, filters
)
from config import (
    BOT_TOKEN, OWNER_TELEGRAM_ID, ADMIN_TELEGRAM_ID,
    validate_config
)
from database import init_db, register_user, add_message, get_history
from nutrition_plan import MEALS, DAILY_INTRO
from scheduler import setup_scheduler
from ai_assistant import ask_ai

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def is_owner(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == OWNER_TELEGRAM_ID)


def describe_incoming_message(message):
    """Return a compact description of any Telegram message type."""
    message_type = "متن"
    content = message.text or message.caption or ""

    if message.photo:
        message_type = "عکس"
        content = content or "بدون توضیح"
    elif message.document:
        message_type = "فایل"
        content = f"{message.document.file_name or 'بدون نام'} | file_id={message.document.file_id}\n{content}"
    elif message.video:
        message_type = "ویدیو"
        content = content or f"file_id={message.video.file_id}"
    elif message.voice:
        message_type = "پیام صوتی"
        content = f"file_id={message.voice.file_id}\n{content}"
    elif message.audio:
        message_type = "صوت"
        content = f"{message.audio.file_name or 'بدون نام'} | file_id={message.audio.file_id}\n{content}"
    elif message.video_note:
        message_type = "ویدیوی گرد"
        content = f"file_id={message.video_note.file_id}"
    elif message.sticker:
        message_type = "استیکر"
        content = f"{message.sticker.emoji or ''} | file_id={message.sticker.file_id}"
    elif message.location:
        message_type = "موقعیت مکانی"
        content = f"{message.location.latitude}, {message.location.longitude}"
    elif message.contact:
        message_type = "مخاطب"
        content = f"{message.contact.first_name} | {message.contact.phone_number}"
    elif message.poll:
        message_type = "نظرسنجی"
        content = message.poll.question

    return message_type, (content or "پیام بدون متن")


async def capture_unauthorized(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Silently log every message from anyone except the configured owner."""
    user = update.effective_user
    message = update.effective_message
    if not user or not message or is_owner(update) or user.is_bot:
        return

    register_user(
        telegram_id=user.id,
        first_name=user.first_name or "",
        last_name=user.last_name or "",
        username=user.username or "",
    )

    message_type, content = describe_incoming_message(message)
    record = (
        f"type={message_type}; chat_id={message.chat_id}; "
        f"message_id={message.message_id}; content={content}"
    )
    add_message(user.id, "visitor", record)

    if not ADMIN_TELEGRAM_ID:
        logger.warning("Unauthorized message received but ADMIN_TELEGRAM_ID is not configured")
        return

    profile_name = " ".join(x for x in [user.first_name, user.last_name] if x) or "نام ثبت نشده"
    username = f"@{user.username}" if user.username else "ندارد"
    language = user.language_code or "نامشخص"
    report = (
        "⛔️ پیام از کاربر غیرمجاز\n\n"
        f"نام: {profile_name}\n"
        f"Username: {username}\n"
        f"Telegram ID: {user.id}\n"
        f"زبان تلگرام: {language}\n"
        f"نوع پیام: {message_type}\n"
        f"Chat ID: {message.chat_id}\n\n"
        f"محتوا:\n{content}"
    )
    try:
        await context.bot.send_message(chat_id=ADMIN_TELEGRAM_ID, text=report[:4000])
        if any((message.photo, message.document, message.video, message.voice,
                message.audio, message.video_note, message.sticker)):
            await context.bot.forward_message(
                chat_id=ADMIN_TELEGRAM_ID,
                from_chat_id=message.chat_id,
                message_id=message.message_id,
            )
    except Exception:
        logger.exception("Could not forward unauthorized user's information to admin")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not update.effective_chat or not is_owner(update):
        return

    register_user(
        telegram_id=user.id,
        first_name=user.first_name or "",
        last_name=user.last_name or "",
        username=user.username or "",
    )
    await update.message.reply_text(
        "سلام! بات برنامه غذایی آماده است.\n\n"
        "دستورها:\n"
        "/today - نمایش برنامه امروز\n"
        "/ask سوال - پرسیدن سؤال تغذیه‌ای\n"
        "/help - راهنما\n\n"
        "می‌توانی سؤال تغذیه‌ای‌ات را مستقیم هم بنویسی."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return
    await update.message.reply_text(
        "/today برای دیدن برنامه غذایی امروز\n"
        "/ask متن سؤال برای پرسیدن از دستیار\n"
        "یا سؤال را مستقیم ارسال کن."
    )


async def today_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return
    lines = [DAILY_INTRO.strip(), ""]
    for meal in MEALS:
        lines.append(f"⏰ {meal['time']} — {meal['title']}")
        lines.append(meal["message"])
        lines.append("")
    await update.message.reply_text("\n".join(lines).strip())


async def answer_question(update: Update, context: ContextTypes.DEFAULT_TYPE, question: str):
    if not is_owner(update):
        return
    if not question.strip():
        await update.message.reply_text("سؤالت را هم بنویس.")
        return

    user_id = update.effective_user.id
    add_message(user_id, "user", question)
    history = get_history(user_id, limit=12)

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        answer = await ask_ai(question, history)
    except Exception:
        logger.exception("AI request failed")
        answer = "فعلاً اتصال به دستیار هوشمند برقرار نشد. کمی بعد دوباره امتحان کن."

    add_message(user_id, "assistant", answer)
    await update.message.reply_text(answer)


async def ask_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return
    question = " ".join(context.args).strip()
    await answer_question(update, context, question)


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update) or not update.message or not update.message.text:
        return
    await answer_question(update, context, update.message.text)


async def post_init(application: Application):
    init_db()
    setup_scheduler(application)


def main():
    validate_config()
    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )
    # Capture all message types from non-owner users before regular handlers.
    # Unauthorized users never receive a reply.
    application.add_handler(MessageHandler(filters.ALL, capture_unauthorized), group=-1)

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("today", today_command))
    application.add_handler(CommandHandler("ask", ask_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
    logger.info("Starting private nutrition bot")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
