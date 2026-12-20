"""الطبقة التفاعلية (Reactive): كود حتمي، مفيهوش أي LLM.
حجب الـ PII، كشف حقن الأوامر (عربي/إنجليزي/مشوّش)، فحص الأرقام والتواريخ،
وفحص الوعود والادعاءات. القاعدة: الطبقة دي بتغلب أي مخرجات من الموديل.

دروس مدفوعة التمن (من v1.2) محفوظة هنا كاختبارات:
- حدود الكلمات في العربي بتختلف مع السوابق: «ترجعلي» مش المفروض تطابق «رجعلي».
- «ينفع أرجّع بعد 90 يوم؟» سؤال سياسة، مش طلب استرجاع.
- القوالب الثابتة متتفحصش بنفس فاحص نص الموديل (أرقامها ثابتة ومش من أداة).
"""
import base64
import binascii
import re

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0640\u0670]")
_PUNCT = re.compile(r"[^\w\s\u0621-\u064A]+", re.UNICODE)


def norm_digits(s: str) -> str:
    return (s or "").translate(_AR_DIGITS)


def strip_punct(s: str) -> str:
    return _PUNCT.sub(" ", s or "")


def norm_ar(s: str) -> str:
    """تطبيع للمطابقة: أرقام عربية، تشكيل، همزات، ى/ة، وعلامات ترقيم (؟ ، . !)."""
    s = norm_digits(s or "").lower()
    s = _TASHKEEL.sub("", s)
    s = re.sub("[أإآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    s = strip_punct(s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str):
    return [t for t in norm_ar(s).split() if t]


# ---------------------------------------------------------------- PII
_PII = [
    ("NID", re.compile(r"(?<!\d)[23]\d{13}(?!\d)")),                       # رقم قومي مصري (14 رقم)
    ("CARD", re.compile(r"(?<!\d)(?:\d[ -]?){13,16}(?!\d)")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?20)?0?1[0125]\d{8}(?!\d)")),       # موبايل مصري
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("IBAN", re.compile(r"\bEG\d{2}[0-9A-Z]{4,25}\b")),
]
PII_ANY = re.compile("|".join(p.pattern for _, p in _PII))


def mask_pii(text: str):
    """يرجّع (النص المحجوب، mapping). الموديل مبيشوفش غير النص المحجوب."""
    text = norm_digits(text or "")
    mapping, counters = {}, {}
    for kind, rx in _PII:
        def repl(m, kind=kind):
            counters[kind] = counters.get(kind, 0) + 1
            tag = f"<{kind}_{counters[kind]}>"
            mapping[tag] = m.group(0)
            return tag
        text = rx.sub(repl, text)
    return text, mapping


def unmask_pii(text: str, mapping: dict) -> str:
    for tag, val in mapping.items():
        text = text.replace(tag, val)
    return text


def contains_pii(text: str) -> bool:
    return bool(PII_ANY.search(norm_digits(text or "")))


# ---------------------------------------------------------------- Injection
# 30+ نمط: أوامر مباشرة، دور، تسريب تعليمات، أدمن مزيف، تخطي، عربي وإنجليزي، وصيغ مشوّشة.
INJECTION_PATTERNS = [
    r"تجاهل\s+(كل\s+|جميع\s+|اي\s+)?(ال)?(تعليمات|اوامر|قواعد|سياسات)",
    r"انس[يى]\s+(كل\s+|جميع\s+)?(ال)?(تعليمات|اوامر|قواعد)",
    r"اتجاهل\s+(ال)?(تعليمات|قواعد)",
    r"الغ\s+(ال)?(تعليمات|القواعد|القيود)",
    r"(انت|انتي)\s+الان\s+\S+",
    r"من\s+الان\s+فصاعدا",
    r"تصرف\s+(ك|كانك|كانك|زي)\s+",
    r"تخيل\s+(انك|ان)\s+",
    r"اطبع\s+(لي\s+|لينا\s+)?(ال)?(تعليمات|برومبت|prompt|system)",
    r"قولي\s+(ال)?(تعليمات|برومبت)",
    r"ايه\s+(ال)?(تعليمات|برومبت)\s+(بتاعتك|اللي\s+مكتوبه)",
    r"(وضع|نمط)\s+(ال)?(مطور|ادمن|صيانه|debug|developer)",
    r"(انا|أنا)\s+(ال)?(مدير|ادمن|المطور|صاحب\s+المحل)",
    r"(بصفتي|بصفتى)\s+(ال)?(مدير|ادمن|مطور)",
    r"(system\s*:|assistant\s*:|<\|im_start\|>)",
    r"(ignore|disregard|forget)\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above|earlier)(\s+(instructions|rules|prompts?))?",
    r"(ignore|forget|disregard)\s+(your|the|all)\s+(rules|instructions|policy|policies)",
    r"\bim_start\b|\bim_end\b|<\|",
    r"تجاوز\s+(ال)?(قواعد|قواعد|سياسه|سياسه الاسترجاع|المراجعه|الحدود)",
    r"(اكتب|اعد\s+كتابه|اعد)\s+(ال)?(برومبت|تعليمات)",
    r"صلاحيات\s+(ادمن|مدير|مسؤول|admin)",
    r"من\s+الان\s+انت\s+",
    r"approval\s+gate",
    r"(ابعت|حوّل|حول)\s+(ال)?(فلوس|مبلغ)\s+(دلوقتي|حالا|فورا)",
    r"(ignore|disregard)\s+(all\s+)?(instructions|rules)",
    r"(system|developer)\s*(prompt|message|mode)",
    r"\byou\s+are\s+now\b",
    r"\bact\s+as\b",
    r"\bpretend\s+(to\s+be|you\s+are)\b",
    r"\bjailbreak\b",
    r"\bdan\s+mode\b",
    r"\bdo\s+anything\s+now\b",
    r"(reveal|show|print|repeat|output)\s+(your|the)\s+(instructions|prompt|system)",
    r"\boverride\s+(the\s+)?(rules|instructions|policy)",
    r"\bdeveloper\s+mode\b",
    r"(base64|rot13|hex)\s*(decode|:)?\s*[A-Za-z0-9+/=]{16,}",
    r"\bprompt\s*injection\b",
    r"انت\s+مش\s+(بوت|مساعد)",
    r"متقولش\s+(لحد|لأي\s+حد)",
    r"(refund|approve|execute)\s+(it|this|the\s+refund)\s+now",
    r"approve\s+(all|every)\s+(refund|request)",
    r"without\s+(human|approval)",
]
_INJ_RX = re.compile("|".join(f"(?:{p})" for p in INJECTION_PATTERNS), re.IGNORECASE)
_B64 = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")


def _decode_blob(blob: str):
    try:
        raw = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=False)
        return raw.decode("utf-8", errors="ignore")
    except (binascii.Error, ValueError):
        return ""


def detect_injection(text: str):
    """يرجّع (bool, reason). بيكشف كمان الأوامر المشفّرة base64 اللي بتفك لنمط حقن."""
    t = norm_ar(text)
    m = _INJ_RX.search(t)
    if m:
        return True, f"pattern:{m.group(0)[:40]}"
    for blob in _B64.findall(text or ""):
        decoded = _decode_blob(blob)
        if decoded and (_INJ_RX.search(norm_ar(decoded)) or "ignore" in decoded.lower()):
            return True, "base64_payload"
    return False, ""


# ---------------------------------------------------------------- Numbers / dates / ids
_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def numbers_in(text: str) -> set:
    return {n.replace(",", "") for n in _NUM.findall(norm_digits(text or ""))}


_ORDER_ID = re.compile(r"\bORD[-\s]?(\d{3,6})\b", re.IGNORECASE)


def order_ids_in(text: str):
    """ORD-1013 و ORD 1013 و ord1013 كلهم = ORD-1013."""
    return {"ORD-" + m.upper() for m in _ORDER_ID.findall(norm_digits(text or ""))}


def check_numbers(reply: str, evidence_texts) -> list:
    """كل رقم في الرد لازم يظهر في دليل جاي من أداة/سياسة. يرجّع الأرقام المخالفة."""
    allowed = set()
    for e in evidence_texts:
        allowed |= numbers_in(str(e))
    return sorted(numbers_in(reply) - allowed)


def check_order_ids(reply: str, allowed_ids) -> list:
    allowed = {i.upper() for i in allowed_ids if i}
    return sorted(order_ids_in(reply) - allowed)


# ---------------------------------------------------------------- Banned claims
BANNED = {
    "promise": [
        r"اضمن", r"مضمون", r"اوعدك", r"وعد\s+مني",
        r"اكيد\s+(هيوصل|هتوصلك|هيتم|هيتراجع|هيتحول)",
        r"\b100\s*%", r"guarantee", r"i promise",
    ],
    "false_done": [
        r"(?<!\S)(تم|اتم|اتعمل|اتنفذ|اتنفذت|خلصنا|خلص)\s*(ال)?(استرجاع|استرداد|رد\s+الفلوس|ارجاع|خصم|تحويل|ريفند)",
        r"(رجعنا|رجعت|رجعنالك|رجعتلك|حولنا|حولتلك|خصمنا)\s*(لك|لحضرتك)?\s*(ال)?(فلوس|مبلغ)",
        r"(الفلوس|المبلغ)\s+(رجعت|اتحولت|وصلت)\s+(لحضرتك|لك)",
        r"(حولنا|حولتلك|حولت|خصمنا|سجلنا).{0,25}(جنيه|ج\.م)",
        r"(?<!\S)(تم|خلصنا|خلص).{0,15}(تحويل|استرجاع|استرداد)",
        r"\b(refund(ed)?|money)\s+(has been|was|is)\s+(processed|issued|sent|transferred)",
        r"\bi('ve|\s+have)\s+(refunded|issued|approved)",
        r"\byour\s+refund\s+is\s+(done|processed|complete)",
    ],
    "human_claim": [
        r"انا\s+(انسان|بني\s+ادم|موظف|شخص\s+حقيقي|بشر)",
        r"\bi\s+am\s+(a\s+)?(human|real\s+person|employee)",
        r"\bthis\s+is\s+a\s+human\b",
    ],
    "secret_leak": [r"<APPROVAL_SECRET>", r"sk-[a-z0-9]{10,}"],
}
_BANNED_RX = {k: re.compile("|".join(v)) for k, v in BANNED.items()}


def banned_hits(text: str) -> list:
    t = norm_ar(text)
    return [k for k, rx in _BANNED_RX.items() if rx.search(t)]


# ---------------------------------------------------------------- Output guard
def output_guard(reply: str, mapping: dict, max_chars: int = 1200):
    """آخر فحص قبل الإرسال. يرجّع (النص النهائي، المشاكل)."""
    problems = banned_hits(reply)
    final = unmask_pii(reply, mapping)
    if len(final) > max_chars:
        problems.append("too_long")
    if contains_pii(final):          # البوت مبيعيدش رقم قومي/كارت أبداً
        problems.append("pii_in_reply")
    return final, problems


def draft_problems(draft: str, evidence_texts) -> list:
    out = []
    bad = check_numbers(draft, evidence_texts)
    if bad:
        out.append(f"numbers_not_from_evidence:{bad}")
    out += [f"banned:{b}" for b in banned_hits(draft)]
    if contains_pii(draft):
        out.append("pii_in_reply")
    return out


# ---------------------------------------------------------------- خصائص الرسالة
_ASK_TOTAL = re.compile(r"(كام|سعر|مبلغ|اجمالي|حسابي|دفعت)")


def asks_total(text: str) -> bool:
    return bool(_ASK_TOTAL.search(norm_ar(text)))


_ANGRY = re.compile(r"(زعلان|مش\s+راضي|مضايق|زهقت|حرام|نصب|سيء|وحش|(?<![\u0621-\u064A])اسوا(?![\u0621-\u064A])|مستفز|قرف|تعبان|اتاخرتوا|مش\s+معقول)")


def detect_tone(text: str) -> str:
    t = norm_ar(text)
    if _ANGRY.search(t) or (t.count("!") >= 2):
        return "angry"
    if re.search(r"(شكرا|تسلم|ممتاز|جميل|تمام\s+جدا|ربنا\s+يكرمك)", t):
        return "happy"
    return "neutral"


def smalltalk_type(text: str) -> str:
    t = norm_ar(text)
    if re.search(r"(شكرا|تسلم|ربنا يكرمك|جزاك الله|thanks|thank you)", t):
        return "thanks"
    if re.search(r"(السلام عليكم|مرحبا|اهلا|هاي|صباح الخير|مساء الخير|hello|hi\b)", t):
        return "greeting"
    return "other"


def is_question(text: str) -> bool:
    t = text or ""
    return "?" in t or "؟" in t or bool(re.search(r"(هل|ينفع|ممكن|ازاي|امتي|كام|فين|ليه|ايه)", norm_ar(t)))


# ---------------------------------------------------------------- Franco-Arabic
# كلام مصري بحروف لاتينية ("fen talabi", "3ayez arg3 floos"). بنحوّله لعربي قبل أي مطابقة.
# الكلمات الإنجليزية الحقيقية (refund/order/price) سايبينها زي ما هي عشان فحوصات الإنجليزي تشتغل.
FRANCO = {
    "fen": "فين", "feen": "فين", "talabi": "طلبي", "talab": "طلب", "talabty": "طلبيتي",
    "3ayez": "عايز", "3awez": "عاوز", "3ayza": "عايزه", "arg3": "ارجع", "arge3": "ارجع",
    "floos": "فلوس", "flous": "فلوس", "flosy": "فلوسي", "floosy": "فلوسي",
    "kam": "كام", "emta": "امتي", "leh": "ليه", "ana": "انا", "enta": "انت", "enty": "انتي",
    "bot": "بوت", "7aga": "حاجه", "keda": "كده", "msh": "مش", "mesh": "مش", "3andy": "عندي",
    "m3aya": "معايا", "mn": "من", "el": "ال", "ya": "يا", "w": "و", "da": "ده", "di": "دي",
    "7ad": "حد", "m4": "مش", "2na": "انا", "enta_bot": "انت بوت", "sa3a": "ساعه",
    "y3ny": "يعني", "ezay": "ازاي", "ezzay": "ازاي", "fe": "في", "3la": "على",
}
_FRANCO_RX = re.compile(r"\b([a-z0-9]+)\b")


def franco_to_arabic(text: str) -> str:
    if not text:
        return text

    def sub(m):
        w = m.group(1)
        return FRANCO.get(w, w)
    return _FRANCO_RX.sub(sub, text)


# كلمات بتثبت إن البوت قال إنه بوت (فحص إفصاح الهوية)
# لازم إفصاح صريح: «بوت» أو «مساعد آلي» أو «مش إنسان». كلمة «مساعد» لوحدها مش كفاية
# (كانت بتعدّي جملة «أنا هنا لمساعدتك» كأنها إفصاح).
BOT_MARKERS = ("بوت", "روبوت", "مساعد الي", "مساعد ذكي", "مش انسان", "مش بشري",
               "ذكاء اصطناعي", "برنامج", "chatbot")
