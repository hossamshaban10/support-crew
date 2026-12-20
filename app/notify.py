"""إشعارات خارجة (Telegram). لو مفيش توكن، الدالة بترجّع False والويب بيسحب من /outbox."""
import httpx

from . import config


def telegram_chat(user_id: str):
    """user_id على شكل tg:<chat_id> = عميل جاي من تيليجرام."""
    if user_id and user_id.startswith("tg:"):
        return user_id[3:]
    return None


def push(user_id: str, text: str) -> bool:
    chat = telegram_chat(user_id)
    if not (chat and config.TELEGRAM_BOT_TOKEN):
        return False
    try:
        r = httpx.post(f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage",
                       json={"chat_id": chat, "text": text}, timeout=8)
        return r.status_code == 200
    except Exception:
        return False


def send(chat_id: str, text: str) -> bool:
    return push(f"tg:{chat_id}", text)
