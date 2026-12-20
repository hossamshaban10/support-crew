"""طبقة الـ LLM: Gemini (مجاني) + Groq احتياطي، مع failover بين الموديلات.

الأدوار: Writer/Supervisor/Policy ← Gemini أولاً، و Critic ← Groq أولاً (موديل مختلف،
عشان الـ Critic ميوافقش على غلطات الـ Writer).

أربع أوضاع (LLM_PROVIDER):
- auto/gemini/groq : موديلات حقيقية. من غير مفاتيح = offline.
- mock             : مخرجات ثابتة صالحة للمخطط — للـ CI، بيختبر الأنابيب مش الجودة.
- stub             : ممثل اختبار بيكتب صياغات مختلفة (llm_stub) — لاختبار «الردود ديناميكية».
- offline (افتراضي من غير مفاتيح): كل الدوال بترجّع None، والكود بيستخدم القوالب الحتمية.

الدرس المحفوظ من v1.2: جوجل شالت موديل من غير إنذار والكود كان بيبلع الخطأ؛
دلوقتي أي 400/403/404 = موديل ميت، بيتشال، وبيتسجل في /api/health وفي الـ trace.
"""
import json
import re
import threading
import time

import httpx

from . import config, llm_stub

stats = {"calls": 0, "failures": 0, "last_error": None, "provider": None,
         "gemini_model": None, "dead_models": []}

_ROLE_ORDER = {"critic": config.CRITIC_PROVIDERS, "default": config.WRITER_PROVIDERS}


def mode() -> str:
    if config.LLM_PROVIDER in ("mock", "stub"):
        return config.LLM_PROVIDER
    if any(_have(p) for p in ("gemini", "groq")):
        return "live"
    return "offline"


def _have(provider: str) -> bool:
    return bool({"gemini": config.GEMINI_API_KEY, "groq": config.GROQ_API_KEY}[provider])


def available(role: str = "default") -> bool:
    return mode() != "offline"


def diagnostics() -> dict:
    return {"mode": mode(), "provider": stats["provider"], "calls": stats["calls"],
            "failures": stats["failures"], "gemini_model": stats["gemini_model"],
            "dead_models": list(stats["dead_models"]), "last_error": stats["last_error"]}


def _providers(role):
    if config.LLM_PROVIDER in ("gemini", "groq"):
        return [config.LLM_PROVIDER]
    return _ROLE_ORDER.get(role, _ROLE_ORDER["default"])


def _gemini_models():
    seen, out = set(), []
    for m in [config.GEMINI_MODEL] + list(config.GEMINI_MODEL_FALLBACKS):
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


def _gemini(system, user, want_json):
    transient = []
    for model in _gemini_models():
        if model in stats["dead_models"]:
            continue
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0.7,
                                     **({"responseMimeType": "application/json"} if want_json else {})}}
        try:
            r = httpx.post(url, params={"key": config.GEMINI_API_KEY}, json=body, timeout=config.LLM_TIMEOUT)
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            stats["gemini_model"], stats["provider"] = model, "gemini"
            return text
        except Exception as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            stats["last_error"] = f"gemini:{model}:{type(e).__name__}:{str(e)[:160]}"
            if code in (400, 403, 404):
                if model not in stats["dead_models"]:
                    stats["dead_models"].append(model)
            else:
                transient.append(e)
    if transient:
        raise transient[0]
    raise RuntimeError("كل موديلات Gemini مش متاحة: " + ", ".join(stats["dead_models"]))


def _groq(system, user, want_json):
    body = {"model": config.GROQ_MODEL, "temperature": 0.7,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if want_json:
        body["response_format"] = {"type": "json_object"}
    last = None
    for attempt in range(2):
        try:
            r = httpx.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                           timeout=config.LLM_TIMEOUT, headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"})
            r.raise_for_status()
            stats["provider"] = "groq"
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            last = e
            stats["last_error"] = f"groq:{config.GROQ_MODEL}:{type(e).__name__}:{str(e)[:160]}"
            time.sleep(0.5 * (attempt + 1))
    raise last


# ------------------------------------------------------------------ mock / stub
def _mock(role: str, want_json: bool, ctx: dict):
    """مخرجات ثابتة صالحة للمخطط. مش بتقيس جودة — بتثبت إن الأنابيب شغالة."""
    return llm_stub.mock_text(role, want_json, ctx)


# ------------------------------------------------------------------ حد المعدل (RPM)
class RateLimiter:
    """بيضمن إن مفيش أكتر من RPM طلب في الدقيقة — الخطة المجانية لـ Gemini بتقف عند 15.
       شغال عبر الـ threads: الحجز جوه قفل، والنوم بره."""

    def __init__(self, rpm: int):
        self.interval = 60.0 / max(1, int(rpm))
        self._lock = threading.Lock()
        self._next = 0.0

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            wait = max(0.0, self._next - now)
            self._next = max(now, self._next) + self.interval
        if wait > 0:
            time.sleep(wait)


_limiter = None


def set_rate_limit(rpm) -> None:
    """تفعيل حد المعدل (0 أو None = من غير حد). الـ eval بيستخدمه عشان ما يضربش 429."""
    global _limiter
    _limiter = RateLimiter(rpm) if rpm and int(rpm) > 0 else None


def complete(role: str, system: str, user: str, want_json: bool = False, ctx: dict = None):
    """يرجّع نص أو None (لو مفيش provider شغال). الـ Agent هو اللي يقرر يعمل إيه لو None."""
    m = mode()
    if m == "offline":
        return None
    if m == "mock":
        return _mock(role, want_json, ctx or {})
    if m == "stub":
        if role == "critic":
            return json.dumps(llm_stub.critic_json((ctx or {}).get("facts") or {}, (ctx or {}).get("draft") or ""))
        if (ctx or {}).get("want_intents"):
            return json.dumps({"intents": []})
        if (ctx or {}).get("quote") is not None:
            return json.dumps({"answerable": True, "quote": ctx["quote"]})
        return llm_stub.writer_text((ctx or {}).get("facts") or {}, attempt=int((ctx or {}).get("attempt") or 0))
    for prov in _providers(role):
        if not _have(prov):
            continue
        if _limiter is not None:
            _limiter.acquire()
        try:
            stats["calls"] += 1
            return (_gemini if prov == "gemini" else _groq)(system, user, want_json)
        except Exception:
            stats["failures"] += 1
    return None


def parse_json(text):
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
