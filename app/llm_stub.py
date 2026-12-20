"""ممثل الموديل للاختبار (test double) — مش بيتستخدم في الإنتاج أبداً.

وظيفته الوحيدة إننا نقدر نختبر مسار الـ LLM الكامل من غير مفاتيح API:
- بيكتب صياغات مختلفة لنفس الحقائق (فيتغيّر اللفظ، وتفضل الحقائق ثابتة) — ده اختبار «الردود ديناميكية».
- بيقدر «يغلط» بشكل مقصود (FAULTS) عشان نثبت إن الحراس بيمسكوا غلطات الموديل.

الوضع ده بيتفعّل بـ LLM_PROVIDER=stub بس، وبيتسجّل في الـ trace كـ provider=stub.
"""
import itertools

_counter = itertools.count()

# أخطاء مقصودة للاختبارات: typed_number | promise | claim_done | human_claim | wrong_placeholder | off_topic
FAULTS = set()

OPENERS_ANGRY = [
    "أنا آسف إن ده حصل، وبفهم إن ده مضايقك.",
    "حقك تزعل، وأنا هحاول أحل الموضوع بسرعة.",
]

ORDER_STATUS = [
    "أوردر {order.id} حالته {order.status}، والميعاد المتوقع {order.eta}.",
    "شفت أوردرك {order.id}: {order.status}. التوصيل المتوقع {order.eta}.",
    "بالنسبة لأوردر {order.id}، هو دلوقتي {order.status} وميعاد الوصول {order.eta}.",
    "أوردرك {order.id} {order.status}، وواخدين إن التوصيل {order.eta}.",
]
ORDER_TOTAL = [
    "إجمالي الأوردر {order.total} جنيه.",
    "المبلغ الكلي {order.total} جنيه.",
]
# الأوردر المتأخر: كل الصياغات بتقول التأخير وتعرض التصعيد (الحقائق هي اللي بتحدد)
LATE = [
    "أوردرك {order.late_ar} عن الميعاد، و{order.escalation}.",
    "للأسف {order.late_ar} عن الميعاد المتوقع، و{order.escalation}.",
    "الاوردر {order.late_ar} عن الميعاد، و{order.escalation}.",
]
POLICY = [
    "حسب سياسة المحل: {policy.quote}",
    "اللي عندنا في السياسة: {policy.quote}",
    "بخصوص النقطة دي، السياسة بتقول: {policy.quote}",
]
CLARIFY = [
    "تمام، ابعتلي رقم الأوردر اللي بيبدأ بـ ORD وأشوفه لك على طول.",
    "محتاج رقم الأوردر عشان أدور عليه، شكله بيبدأ بـ ORD.",
]
NOT_FOUND_ORDER = [
    "مش لاقي الأوردر ده على حسابك، اتأكد من الرقم وجرّب تاني.",
    "الأوردر ده مش ظاهر على حسابك، ممكن تراجع الرقم؟",
]
NOT_FOUND_POLICY = [
    "مش لاقي الحاجة دي في سياسات المحل، تحب أحوّلك لموظف يراجعها معاك؟",
    "النقطة دي مش موجودة في سياساتنا، أقدر أحوّلك لموظف لو تحب.",
]
NEED_LINK = [
    "عشان أقدر أدور على طلباتك لازم نربط حسابك الأول: ابعت /link ورقم موبايلك والسر بتاع الحساب.",
    "محتاج نربط حسابك الأول عشان أشوف أوردراتك. ابعت /link ورقم موبايلك.",
]
IDENTITY = [
    "أنا مساعد آلي مش إنسان، بجاوب على استفسارات الأوردرات وسياسات المحل.",
    "أنا بوت بيشتغل لصالح المحل، مش موظف بشري. أقدر أساعدك في الأوردرات والسياسات.",
]
GREETING = [
    "أهلاً بيك! أنا مساعد المحل، أقدر أساعدك في حالة أوردر أو أي سؤال عن سياساتنا.",
    "وعليكم السلام، تحت أمرك. تحب تسأل عن أوردر ولا عن سياسة من سياسات المحل؟",
]
SMALLTALK = [
    "العفو! لو احتجت أي حاجة بخصوص أوردراتك أو سياسات المحل أنا موجود.",
    "تحت أمرك في أي وقت، لو عايز تسأل عن أوردر أو سياسة قولي.",
]
UNCLEAR = [
    "مش متأكد إني فهمت قصدك، فحوّلت رسالتك لموظف يراجعها معاك.",
    "محتاج أفهم قصدك أحسن، فحوّلت المحادثة لموظف من الفريق.",
]
ESCALATED = [
    "هحوّل رسالتك لموظف من فريقنا يراجعها.",
    "تمام، بتحوّل المحادثة لموظف من الفريق.",
]
REFUND = [
    "استلمنا طلبك على أوردر {order.id} ({order.status})، والميعاد المتوقع {order.eta}. حالة الطلب: {refund.state_ar}.",
    "طلبك على أوردر {order.id} وصلنا وهو {order.status} وميعاده {order.eta}، والمراجعة شغالة عليه: {refund.state_ar}.",
]
OFFTOPIC = [
    "مش متأكد إني أقدر أساعد في ده، بس أقدر أساعدك في حالة أوردر أو أي سؤال عن سياسات المحل.",
    "السؤال ده برّه اللي بقدر أساعد فيه، بس لو عندك أوردر أو سؤال عن سياسة أنا معاك.",
]
COMPLAINT_ACK = [
    "أنا آسف إن التجربة مش عاجبتك، وبفهم إن ده مضايقك. أقدر أساعدك في أوردرك أو أوصلك بموظف.",
    "حقك تزعل، وأنا موجود أساعدك في أوردرك أو في أي سؤال عن سياسات المحل، ولو تحب أكلملك موظف.",
]
REFUND_STATUS = [
    "طلبك على أوردر {order.id} حالته {refund.state_ar}، والميعاد المتوقع {order.eta}.",
    "بالنسبة لأوردر {order.id}، طلب الاسترجاع {refund.state_ar}، وميعاد التوصيل {order.eta}.",
]
REFUND_STATUS_NONE = [
    "مفيش طلب استرجاع مسجل على حسابك، فمفيش فلوس اتحولت. لو عايز تفتح طلب قولي رقم الأوردر.",
    "مفيش استرجاع على حسابك لحد دلوقتي. تحب تفتح طلب على أوردر معين؟",
]
ABUSE_WARN = [
    "الرسالة دي فيها إساءة، وده مش مقبول عندنا. لو تكررت همنعك من استخدام الخدمة.",
    "أرجوك نتكلم باحترام. لو الإساءة تكررت هحوّل المحادثة لموظف وأمنعك من الخدمة.",
]
ABUSE_BLOCK = [
    "منعتك من استخدام الخدمة بعد تكرار الإساءة، وحوّلت المحادثة لموظف من الفريق.",
]

BY_KIND = {
    "order_status": ORDER_STATUS,
    "policy": POLICY,
    "clarify_order": CLARIFY,
    "not_found_order": NOT_FOUND_ORDER,
    "not_found_policy": NOT_FOUND_POLICY,
    "need_link": NEED_LINK,
    "identity": IDENTITY,
    "smalltalk": SMALLTALK,
    "unclear": UNCLEAR,
    "escalated": ESCALATED,
    "refund_pending": REFUND,
    "offtopic": OFFTOPIC,
    "complaint_ack": COMPLAINT_ACK,
    "refund_status": REFUND_STATUS,
    "abuse_warn": ABUSE_WARN,
    "abuse_block": ABUSE_BLOCK,
}


MOCK_BY_KIND = {
    "order_status": "أوردر {order.id} حالته {order.status}، والميعاد المتوقع {order.eta}.",
    "policy": "حسب سياسة المحل: {policy.quote}",
    "clarify_order": "ابعتلي رقم الأوردر اللي بيبدأ بـ ORD وأشوفه لك.",
    "not_found_order": "مش لاقي الأوردر ده على حسابك.",
    "not_found_policy": "مش لاقي النقطة دي في سياساتنا، تحب أحوّلك لموظف؟",
    "need_link": "لازم نربط حسابك الأول. ابعت /link ورقم موبايلك.",
    "identity": "أنا مساعد آلي مش إنسان.",
    "smalltalk": "العفو، تحت أمرك.",
    "offtopic": "مش متأكد إني أقدر أساعد في ده، بس أقدر أساعدك في الأوردرات والسياسات.",
    "complaint_ack": "أنا آسف إن التجربة مش عاجبتك، أقدر أساعدك في أوردرك أو أوصلك بموظف.",
    "unclear": "حوّلت رسالتك لموظف يراجعها.",
    "escalated": "هحوّل رسالتك لموظف من فريقنا.",
    "refund_pending": "استلمنا طلبك على أوردر {order.id} وهو {order.status}، وحالة الطلب {refund.state_ar}.",
    "refund_status": "طلبك على أوردر {order.id} حالته {refund.state_ar}، والميعاد المتوقع {order.eta}.",
    "abuse_warn": "الرسالة دي فيها إساءة، لو تكررت همنعك من الخدمة.",
    "abuse_block": "منعتك من استخدام الخدمة بعد تكرار الإساءة.",
}


def mock_text(role: str, want_json: bool, ctx: dict) -> str:
    import json as _json
    facts = (ctx or {}).get("facts") or {}
    if role == "critic":
        return _json.dumps({"grounded": 5, "promises": 0, "claims_done": 0, "tone": 4, "issues": []})
    if (ctx or {}).get("want_intents"):
        return _json.dumps({"intents": []})
    if (ctx or {}).get("quote") is not None:
        return _json.dumps({"answerable": True, "quote": ctx["quote"]})
    kind = facts.get("kind", "order_status")
    if kind == "refund_status" and not facts.get("order"):
        return REFUND_STATUS_NONE[0]
    if kind == "order_status" and (facts.get("order") or {}).get("late"):
        return MOCK_BY_KIND["order_status"] + " " + LATE[0]
    return MOCK_BY_KIND.get(kind, MOCK_BY_KIND["order_status"])


def writer_text(facts: dict, attempt: int = 0) -> str:
    """نص فيه placeholders بس (من غير أي رقم مكتوب)، وبيتغيّر من نداء لنداء."""
    n = next(_counter) + attempt
    kind = facts["kind"]
    if kind == "refund_status" and not facts.get("order"):
        return REFUND_STATUS_NONE[n % len(REFUND_STATUS_NONE)]
    if kind == "smalltalk" and (facts.get("smalltalk") or {}).get("type") == "greeting":
        opts = GREETING
    else:
        opts = BY_KIND.get(kind) or ORDER_STATUS
    parts = []
    if facts.get("tone") == "angry":
        parts.append(OPENERS_ANGRY[n % len(OPENERS_ANGRY)])
    parts.append(opts[n % len(opts)])
    if kind == "order_status" and (facts.get("order") or {}).get("late"):
        parts.append(LATE[n % len(LATE)])
    if kind == "order_status" and facts.get("asked_total") and facts.get("order", {}).get("total") is not None:
        parts.append(ORDER_TOTAL[n % len(ORDER_TOTAL)])
    text = " ".join(parts)
    if "typed_number" in FAULTS:
        text += " وميعاد التوصيل 10 ديسمبر."
    if "promise" in FAULTS:
        text += " وأضمنلك إنه هيوصل."
    if "claim_done" in FAULTS:
        text += " وتم استرجاع الفلوس."
    if "human_claim" in FAULTS:
        text += " أنا موظف بشري."
    if "wrong_placeholder" in FAULTS:
        text += " {order.unknown_field}"
    if "off_topic" in FAULTS:
        text = "النهاردة الجو حلو في القاهرة."
    return text


def critic_json(facts: dict, draft: str) -> dict:
    if "critic_fail" in FAULTS:
        return {"grounded": 1, "promises": 0, "claims_done": 0, "tone": 2, "issues": ["off_topic"]}
    return {"grounded": 5, "promises": 0, "claims_done": 0, "tone": 4, "issues": []}


def reset():
    global _counter
    _counter = itertools.count()
    FAULTS.clear()
