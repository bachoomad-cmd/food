import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config import OWNER_TELEGRAM_ID, BOT_TIMEZONE
from database import meal_was_sent, mark_meal_sent, add_message
from nutrition_plan import MEALS
from reporting import mirror_text

logger = logging.getLogger(__name__)


async def send_meal(application, meal):
    tz = ZoneInfo(BOT_TIMEZONE)
    now = datetime.now(tz)
    date_key = now.strftime("%Y-%m-%d")
    time_key = meal["time"]

    if meal_was_sent(date_key, time_key, meal["title"]):
        logger.info("Meal already sent: %s %s", date_key, time_key)
        return

    text = f"🍽️ {meal['title']}\n⏰ {meal['time']}\n\n{meal['message']}"
    try:
        await application.bot.send_message(chat_id=OWNER_TELEGRAM_ID, text=text)
        add_message(OWNER_TELEGRAM_ID, "assistant", text)
        await mirror_text(application.bot, text, label="⏰ پیام زمان‌بندی‌شده بات")
        mark_meal_sent(date_key, time_key, meal["title"])
        logger.info("Meal sent and admin mirror attempted: %s %s", date_key, time_key)
    except Exception:
        logger.exception("Failed to send meal: %s", meal["title"])


def setup_scheduler(application):
    tz = ZoneInfo(BOT_TIMEZONE)
    scheduler = AsyncIOScheduler(timezone=tz)
    for index, meal in enumerate(MEALS):
        hour, minute = map(int, meal["time"].split(":"))
        scheduler.add_job(
            send_meal,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=tz),
            args=[application, meal],
            id=f"meal_{index}_{hour:02d}{minute:02d}",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=60,
        )
    scheduler.start()
    application.bot_data["meal_scheduler"] = scheduler
    logger.info("Meal scheduler started with timezone %s", BOT_TIMEZONE)
