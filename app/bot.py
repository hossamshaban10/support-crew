"""webhook تيليجرام: بيحوّل تحديث تيليجرام لرسالة في نفس الـ graph، ويبعت الرد.

مفيش polling (serverless ممنوع فيه الـ background workers) — كله webhook.
الـ user_id في النظام = tg:<chat_id> عشان الإشعارات تعرف ترجع لنفس المحادثة.
"""
import httpx

from . import config, graph, notify

MAX_TEXT = 2000


def handle_update(update: dict) -> dict:
    msg = (update or {}).get("message") or (update or {}).get("edited_message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return {"ok": True, "ignored": True}
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT]
    user_id = f"tg:{chat_id}"
    out = graph.handle_message(user_id, text)
    notify.send(str(chat_id), out["reply"])
    return {"ok": True, "conv_id": out["conv_id"], "kind": out.get("kind")}


def set_webhook(public_url: str = "") -> tuple:
    """يسجّل الـ webhook على تيليجرام. بيرجّع (نجح؟، التفاصيل)."""
    if not config.TELEGRAM_BOT_TOKEN:
        return False, "TELEGRAM_BOT_TOKEN مش متسجّل"
    if not config.TELEGRAM_WEBHOOK_SECRET:
        return False, "TELEGRAM_WEBHOOK_SECRET مش متسجّل"
    base = (public_url or config.PUBLIC_BASE_URL).rstrip("/")
    if not base.startswith("https://"):
        return False, "PUBLIC_BASE_URL لازم يكون https://<app>.vercel.app"
    url = f"{base}/telegram/{config.TELEGRAM_WEBHOOK_SECRET}"
    try:
        r = httpx.post(f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/setWebhook",
                       json={"url": url, "secret_token": config.TELEGRAM_WEBHOOK_SECRET}, timeout=10)
        return r.status_code == 200 and r.json().get("ok", False), r.text[:300]
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
