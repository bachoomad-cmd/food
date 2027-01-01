import httpx
from config import (
    GEMINI_API_KEY, GEMINI_MODEL,
    GROQ_API_KEY, GROQ_MODEL,
)

SYSTEM_PROMPT = """
تو یک دستیار تغذیه فارسی‌زبان هستی. پاسخ‌ها باید علمی، روشن، محتاطانه و کاربردی باشند.
تشخیص بیماری، تجویز دارو یا جایگزینی پزشک و متخصص تغذیه انجام نده.
اگر سؤال به بیماری، بارداری، اختلال خوردن، حساسیت غذایی، دارو یا علائم جدی مربوط است،
کاربر را به پزشک یا متخصص تغذیه ارجاع بده. رژیم شخصی‌سازی‌شده پزشکی نساز.
اطلاعات نامطمئن را قطعی بیان نکن. پاسخ را به فارسی بده مگر کاربر زبان دیگری بخواهد.
"""


def _history_for_prompt(history):
    return "\n".join(
        f"{'کاربر' if item['role'] == 'user' else 'دستیار'}: {item['content']}"
        for item in history[-12:]
    )


async def _ask_gemini(question, history):
    prompt = (
        SYSTEM_PROMPT
        + "\n\nگفتگوی اخیر:\n" + _history_for_prompt(history)
        + "\n\nسؤال فعلی کاربر:\n" + question
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent"
    )
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            url,
            params={"key": GEMINI_API_KEY},
            json={"contents": [{"parts": [{"text": prompt}]}]},
        )
        response.raise_for_status()
        data = response.json()
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


async def _ask_groq(question, history):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history[-12:]:
        role = "assistant" if item["role"] == "assistant" else "user"
        messages.append({"role": role, "content": item["content"]})
    if not history or history[-1]["content"] != question:
        messages.append({"role": "user", "content": question})

    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json={
                "model": GROQ_MODEL,
                "messages": messages,
                "temperature": 0.4,
            },
        )
        response.raise_for_status()
        data = response.json()
    return data["choices"][0]["message"]["content"].strip()


async def ask_ai(question, history):
    errors = []
    if GEMINI_API_KEY:
        try:
            return await _ask_gemini(question, history)
        except Exception as exc:
            errors.append(f"Gemini: {exc}")

    if GROQ_API_KEY:
        try:
            return await _ask_groq(question, history)
        except Exception as exc:
            errors.append(f"Groq: {exc}")

    raise RuntimeError(" | ".join(errors) or "No AI provider configured")
