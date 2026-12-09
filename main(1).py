"""Production-ready Telegram AI bot for Render (long polling + Flask health checks)."""
from __future__ import annotations

import logging
import os
import threading
from collections import defaultdict, deque
from typing import Deque

import telebot
from flask import Flask, jsonify
from openai import OpenAI

# ---------------------------------------------------------------------------
# Configuration: set these in Render -> Environment. Never commit secrets.
# OPENAI_API_KEY is preferred; OPEN_AI_KEY is accepted for compatibility.
# ---------------------------------------------------------------------------
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OPENAI_API_KEY = (
    os.getenv("OPENAI_API_KEY") or os.getenv("OPEN_AI_KEY") or ""
).strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
OWNER_ID_RAW = os.getenv("OWNER_ID", "").strip()
OWNER_ID = int(OWNER_ID_RAW) if OWNER_ID_RAW.isdigit() else None

PORT = int(os.getenv("PORT", "10000"))
MAX_HISTORY_MESSAGES = max(2, int(os.getenv("MAX_HISTORY_MESSAGES", "12")))
MAX_TELEGRAM_LENGTH = 4000
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "You are a helpful, accurate, friendly AI assistant. "
    "Reply in the same language as the user whenever practical."
)

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is missing. Add it in Render Environment.")
if not OPENAI_API_KEY:
    raise RuntimeError(
        "OPENAI_API_KEY is missing. Add it in Render Environment "
        "(OPEN_AI_KEY is also accepted)."
    )

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("telegram-ai-bot")

client = OpenAI(api_key=OPENAI_API_KEY, timeout=60.0, max_retries=2)
bot = telebot.TeleBot(BOT_TOKEN, parse_mode=None, threaded=True)
app = Flask(__name__)

# In-memory history: resets on redeploy/restart. Keep a bounded history per chat.
histories: dict[int, Deque[dict[str, str]]] = defaultdict(
    lambda: deque(maxlen=MAX_HISTORY_MESSAGES)
)
history_lock = threading.RLock()


def split_message(message: str, limit: int = MAX_TELEGRAM_LENGTH) -> list[str]:
    """Split long replies without exceeding Telegram's message limit."""
    message = message or "I couldn't generate a response."
    chunks: list[str] = []
    while len(message) > limit:
        split_at = message.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = message.rfind(" ", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        chunks.append(message[:split_at].strip())
        message = message[split_at:].strip()
    if message:
        chunks.append(message)
    return chunks


def send_long_reply(message, text: str) -> None:
    for part in split_message(text):
        bot.reply_to(message, part)


@app.get("/")
def home():
    return "Telegram AI Bot is running.", 200


@app.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "service": "telegram-ai-bot",
        "model": OPENAI_MODEL,
    }), 200


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    bot.reply_to(
        message,
        "👋 Hello! I'm your AI assistant.\n\n"
        "Send me a message and I'll reply using AI.\n\n"
        "Commands:\n"
        "/start - Start the bot\n"
        "/help - Show help\n"
        "/clear - Clear this chat's conversation memory\n"
        "/id - Show your Telegram user ID",
    )


@bot.message_handler(commands=["id"])
def handle_id(message):
    bot.reply_to(message, f"Your Telegram user ID: {message.from_user.id}")


@bot.message_handler(commands=["clear"])
def handle_clear(message):
    with history_lock:
        histories.pop(message.chat.id, None)
    bot.reply_to(message, "✅ This chat's conversation memory has been cleared.")


@bot.message_handler(content_types=["text"])
def handle_text(message):
    user_text = (message.text or "").strip()
    if not user_text or user_text.startswith("/"):
        return

    chat_id = message.chat.id
    try:
        bot.send_chat_action(chat_id, "typing")
        with history_lock:
            history = histories[chat_id]
            previous = list(history)
            request_messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            request_messages.extend(previous)
            request_messages.append({"role": "user", "content": user_text})

        completion = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=request_messages,
        )
        answer = (completion.choices[0].message.content or "").strip()
        if not answer:
            answer = "I couldn't generate a response. Please try again."

        with history_lock:
            history = histories[chat_id]
            history.append({"role": "user", "content": user_text})
            history.append({"role": "assistant", "content": answer})

        send_long_reply(message, answer)

    except Exception:
        logger.exception("Message processing failed for chat_id=%s", chat_id)
        bot.reply_to(
            message,
            "⚠️ Sorry, I couldn't process that message right now. "
            "Please try again in a little while.",
        )


def run_bot() -> None:
    """Start Telegram long polling; clear any previously configured webhook."""
    try:
        bot.delete_webhook(drop_pending_updates=False)
    except Exception:
        logger.exception("Could not delete the previous Telegram webhook")
    logger.info("Starting Telegram polling with model %s", OPENAI_MODEL)
    bot.infinity_polling(
        timeout=30,
        long_polling_timeout=30,
        skip_pending=False,
        allowed_updates=["message"],
    )


if __name__ == "__main__":
    polling_thread = threading.Thread(
        target=run_bot, name="telegram-polling", daemon=True
    )
    polling_thread.start()

    logger.info("Starting health server on port %s", PORT)
    app.run(host="0.0.0.0", port=PORT, threaded=True, use_reloader=False)
