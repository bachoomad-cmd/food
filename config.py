import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_TELEGRAM_ID = int(os.getenv("OWNER_TELEGRAM_ID", "0"))
ADMIN_TELEGRAM_ID = int(os.getenv("ADMIN_TELEGRAM_ID", str(OWNER_TELEGRAM_ID or 0)))
BOT_TIMEZONE = os.getenv("BOT_TIMEZONE", "Asia/Tehran").strip()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

DATABASE_PATH = os.getenv("DATABASE_PATH", "memory.db").strip()


def validate_config():
    missing = []
    if not BOT_TOKEN:
        missing.append("BOT_TOKEN")
    if OWNER_TELEGRAM_ID <= 0:
        missing.append("OWNER_TELEGRAM_ID")
    if not GEMINI_API_KEY and not GROQ_API_KEY:
        missing.append("GEMINI_API_KEY یا GROQ_API_KEY (حداقل یکی لازم است)")
    if missing:
        raise RuntimeError("تنظیمات ناقص است: " + ", ".join(missing))
