"""إعدادات المشروع. كل حاجة قابلة للتغيير من الـ env، ومفيش سر مكتوب في الكود."""
import datetime
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    """قارئ .env بسيط (بدل ما نضيف python-dotenv كاعتمادية)."""
    f = ROOT / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or ""
ON_VERCEL = bool(os.getenv("VERCEL"))
_default_db = "/tmp/shop.db" if ON_VERCEL else str(ROOT / "data" / "shop.db")
DB_PATH = os.getenv("DB_PATH", _default_db)
# ALLOW_DB_RESET=1 هو المفتاح الوحيد اللي بيسمح بمسح/إعادة بناء البيانات. الـ eval والاختبارات بتستخدمه،
# والإنتاج لأ (reset على قاعدة فيها بيانات عملاء = كارثة).
ALLOW_DB_RESET = os.getenv("ALLOW_DB_RESET") == "1"
POLICY_DIR = ROOT / "data" / "policies"

# ---- LLM
# auto: Gemini ثم Groq | gemini | groq | mock (مخرجات ثابتة صالحة للمخطط، للـ CI) | stub (ممثل اختبار بيتغيّر كلامه)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
# جوجل بتشيل أسماء موديلات من غير إنذار؛ الـ llm.py بيجرّب اللي بعده ويسجّل الشغال.
GEMINI_MODEL_FALLBACKS = [m.strip() for m in os.getenv(
    "GEMINI_MODEL_FALLBACKS", "gemini-3.1-flash-lite,gemini-flash-latest").split(",") if m.strip()]
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "12"))
# الـ Writer والـ Critic لازم يكونوا موديلين مختلفين (Critic ميوافقش على غلطات نفسه).
CRITIC_PROVIDERS = [p.strip() for p in os.getenv("CRITIC_PROVIDERS", "groq,gemini").split(",") if p.strip()]
WRITER_PROVIDERS = [p.strip() for p in os.getenv("WRITER_PROVIDERS", "gemini,groq").split(",") if p.strip()]

# ---- RAG
EMBEDDER = os.getenv("EMBEDDER", "hash")          # hash (بيضية، من غير تحميل) | e5 (multilingual-e5-small)
EMBED_DIM = int(os.getenv("EMBED_DIM", "384"))
RAG_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.45"))
POLICY_EXTRACT_CONF = float(os.getenv("POLICY_EXTRACT_CONF", "0.75"))
ANSWER_MIN_COVERAGE = float(os.getenv("ANSWER_MIN_COVERAGE", "0.45"))

# ---- حدود وذاكرة
MEMORY_TURNS = int(os.getenv("MEMORY_TURNS", "8"))
MAX_WRITER_RETRIES = int(os.getenv("MAX_WRITER_RETRIES", "2"))
MAX_CRITIC_RETRIES = int(os.getenv("MAX_CRITIC_RETRIES", "2"))
MAX_REPLY_CHARS = int(os.getenv("MAX_REPLY_CHARS", "1200"))

# ---- الأمان
REVIEWER_KEY = os.getenv("REVIEWER_KEY", "change-me")
APPROVAL_SECRET = os.getenv("APPROVAL_SECRET", "change-me-too")
CRON_SECRET = os.getenv("CRON_SECRET", "")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
DEMO_AUTO_REGISTER = os.getenv("DEMO_AUTO_REGISTER", "0") == "1"
LINK_MAX_ATTEMPTS = int(os.getenv("LINK_MAX_ATTEMPTS", "5"))
LINK_WINDOW_MIN = int(os.getenv("LINK_WINDOW_MIN", "15"))

# ---- Utility / Contract Net (وثيقة التصميم 6.3 و6.4)
VALUE_OK = 10.0
HUMAN_COST = 5.0
LOSS = {"order_query": 20.0, "policy": 50.0, "identity": 5.0, "smalltalk": 5.0}

# ---- لعبة الفحص (المحاضرة 4)
VERIFY_COST = 10.0
FRAUD_PRIOR = (1, 99)
AUDIT_PROB = 0.10

# ---- VCG + الـ sweep
REVIEW_SLOTS = int(os.getenv("REVIEW_SLOTS", "2"))
APPROVAL_TIMEOUT_HOURS = int(os.getenv("APPROVAL_TIMEOUT_HOURS", "24"))

# ---- التوليد (نفس البذرة = نفس البيانات)
SEED = int(os.getenv("SEED", "20261220"))


def _today_iso() -> str:
    """تاريخ النهاردة بتوقيت المشروع (مش توقيت السيرفر)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Africa/Cairo"))).date().isoformat()
    except Exception:
        return datetime.date.today().isoformat()


# التاريخ المرجعي للبيانات: النهاردة افتراضياً، عشان الديمو ما يقدمش بعد يومين.
# SEED_TODAY بيثبّته لما نكون عايزين تشغيل قابل للتكرار بالحرف.
SEED_TODAY = os.getenv("SEED_TODAY") or _today_iso()

# ربط سريع للديمو: /link 1234 (آخر 4 أرقام من الموبايل أو السر). يتطفي في الإنتاج.
QUICK_LINK = os.getenv("QUICK_LINK", "1") == "1"


def today() -> datetime.date:
    """«النهاردة» في كل حسابات التأخير — نفس المرجع اللي اتولدت بيه البيانات."""
    return datetime.date.fromisoformat(SEED_TODAY)
SEED_SCALE = os.getenv("SEED_SCALE", "full")          # full | small (small للاختبارات السريعة)

TIMEZONE = os.getenv("APP_TIMEZONE", "Africa/Cairo")
