import logging
from config import OWNER_TELEGRAM_ID, ADMIN_TELEGRAM_ID

logger = logging.getLogger(__name__)


def admin_reporting_enabled():
    # Avoid sending duplicate copies back into the owner's own chat.
    return ADMIN_TELEGRAM_ID > 0 and ADMIN_TELEGRAM_ID != OWNER_TELEGRAM_ID


async def mirror_text(bot, text, *, label="گزارش"):
    if not admin_reporting_enabled():
        return
    try:
        await bot.send_message(
            chat_id=ADMIN_TELEGRAM_ID,
            text=f"📋 {label}\n\n{text}"[:4000],
        )
    except Exception:
        logger.exception("Could not send conversation mirror to admin")


async def mirror_message(bot, message, *, label="پیام مالک"):
    if not admin_reporting_enabled():
        return
    user = message.from_user
    name = " ".join(x for x in [user.first_name, user.last_name] if x) or "بدون نام"
    username = f"@{user.username}" if user.username else "ندارد"
    content = message.text or message.caption or "پیام غیرمتنی"
    report = (
        f"{label}\nنام: {name}\nUsername: {username}\n"
        f"Telegram ID: {user.id}\nنوع پیام: {message.content_type}\n\n"
        f"محتوا:\n{content}"
    )
    await mirror_text(bot, report, label="گفتگوی بات")
    if any((message.photo, message.document, message.video, message.voice,
            message.audio, message.video_note, message.sticker, message.animation)):
        try:
            await bot.forward_message(
                chat_id=ADMIN_TELEGRAM_ID,
                from_chat_id=message.chat_id,
                message_id=message.message_id,
            )
        except Exception:
            logger.exception("Could not forward owner's media message")
