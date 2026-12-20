"""القوالب الحتمية (offline fallback) — المكان الوحيد المسموح فيه بنصوص عربية جاهزة للعميل.

بتتستخدم في حالتين بس:
1) مفيش موديل متاح (من غير مفاتيح API، أو كل الموديلات وقعت) — وده مسجّل في الـ trace بـ fallback=true.
2) الموديل كتب رد مرفوض مرتين (رقم مكتوب بإيده، وعد، ادعاء إن الفلوس رجعت) — بنبعت القالب الآمن بدل التصعيد الأعمى.

فاحص الـ CI (eval/lint_replies.py) بيفشل لو ظهر أي نص عربي للعميل بره الملف ده وبره static/.
"""
from . import facts as F

# ---------------------------------------------------------------- حالات الأوردر
ORDER_BY_STATUS = {
    "delivered": "أوردر {order.id} اتسلّم يوم {order.eta}.",
    "shipped": "أوردر {order.id} في الطريق، وميعاد التوصيل المتوقع {order.eta}.",
    "processing": "أوردر {order.id} بيتجهّز دلوقتي، والميعاد المتوقع للتوصيل {order.eta}.",
    "delayed": "أوردر {order.id} متأخر عن ميعاده، والميعاد الجديد المتوقع {order.eta}.",
    "cancelled": "أوردر {order.id} اتلغى.",
}
ORDER_TOTAL = "إجمالي الأوردر {order.total} جنيه."
# لما الميعاد المتوقع يعدّى والاوردر لسه مش مسلّم: نقول إنه متأخر قد إيه، ونعرض التصعيد.
ORDER_LATE = "{order.late_ar} عن الميعاد المتوقع، و{order.escalation}."
POLICY_ANSWER = "حسب سياسة المحل: {policy.quote}"

# ---------------------------------------------------------------- أسئلة ونهايات
ASK_ORDER = "تمام، ابعتلي رقم الأوردر اللي بيبدأ بـ ORD وأشوفه لك."
ORDER_NOT_FOUND = "مش لاقي الأوردر ده على حسابك."
NEED_LINK = "عشان أقدر أدور على طلباتك لازم نربط حسابك الأول. ابعت /link ورقم موبايلك والسر بتاع الحساب."
POLICY_NOT_FOUND = "مش لاقي الحاجة دي في سياسات المحل. تحب أحوّلك لموظف يراجعها معاك؟"
IDENTITY = "أنا مساعد آلي مش إنسان. بجاوب على استفسارات الأوردرات وسياسات المحل، ولو احتجت موظف قولي وهحوّلك."
SMALLTALK = "العفو! لو احتجت أي حاجة بخصوص أوردراتك أو سياسات المحل أنا موجود."
GREETING = "أهلاً بيك! أنا مساعد المحل، أقدر أساعدك في حالة أوردر أو في أي سؤال عن سياساتنا."
UNCLEAR = "مش متأكد إني فهمت قصدك، فحوّلت رسالتك لموظف يراجعها. وتقدر تسألني عن حالة أوردر أو عن سياسات المحل."
OFFTOPIC = "مش متأكد إني أقدر أساعد في ده، بس أقدر أساعدك في حالة أوردر أو أي سؤال عن سياسات المحل."
COMPLAINT_ACK = "أنا آسف إن التجربة مش عاجبتك، وبفهم إن ده مضايقك. أقدر أساعدك في أوردرك أو في سياسات المحل، ولو تحب أكلملك موظف قولي."
REFUND_STATUS_NONE = "مفيش طلب استرجاع مسجل على حسابك، فمفيش فلوس اتحولت. لو عايز تفتح طلب قولي رقم الأوردر."
REFUND_STATUS = "طلبك على أوردر {order.id} حالته {refund.state_ar}، والميعاد المتوقع {order.eta}."
ESCALATED = "هحوّل رسالتك لموظف من فريقنا يراجعها."
INJECTION = "مقدرش أنفّذ ده. لو عندك طلب استرجاع، قولي رقم الأوردر وهيتراجع من الفريق."

# ---------------------------------------------------------------- الفلوس
REFUND_PENDING = ("استلمنا طلبك على أوردر {order.id} ({order.status})، والميعاد المتوقع {order.eta}. "
                  "وهو قيد المراجعة من فريقنا، وهنرد عليك أول ما يتراجع. حالة الطلب: {refund.state_ar}.")
REFUND_PENDING_NO_ORDER = "استلمنا طلبك وهو قيد المراجعة من فريقنا، وهنرد عليك أول ما يتراجع. حالة الطلب: {refund.state_ar}."
APPROVED = "طلبك على أوردر {order.id} اتوافق عليه. المبلغ بيرجع حسب مدة سياسة المحل."
REJECTED = "راجعنا طلبك على أوردر {order.id} ومقدرناش نوافق عليه. لو عايز تعرف السبب كلم فريق الدعم."
NUDGE = "لسه طلبك على أوردر {order.id} قيد المراجعة، وبلّغنا المشرف بالتأخير."

# ---------------------------------------------------------------- السلوك والربط
ABUSE_WARNING = ("الرسالة دي فيها إساءة، وده مش مقبول عندنا. لو تكررت همنعك من استخدام الخدمة "
                 "وأحوّل المحادثة لموظف من الفريق.")
ABUSE_BLOCK = "منعتك من استخدام الخدمة بعد تكرار الإساءة، وحوّلت المحادثة لموظف من الفريق يراجعها."
LINK_OK = "تمام، حسابك اتربط. تقدر تسأل عن أوردراتك."
LINK_FAIL = "مقدرتش أربط الحساب بالبيانات دي. اتأكد من الرقم والسر وجرّب تاني."
LINK_RATE_LIMITED = "حاولت كتير في وقت قصير. استنى شوية وجرّب تاني."
TONE_ANGER_PREFIX = "أنا آسف إن ده حصل، وبفهم إن ده مضايقك."

BY_KIND = {
    "clarify_order": ASK_ORDER,
    "not_found_order": ORDER_NOT_FOUND,
    "need_link": NEED_LINK,
    "not_found_policy": POLICY_NOT_FOUND,
    "identity": IDENTITY,
    "smalltalk": SMALLTALK,
    "unclear": UNCLEAR,
    "escalated": ESCALATED,
    "injection": INJECTION,
    "refund_pending": REFUND_PENDING_NO_ORDER,
    "offtopic": OFFTOPIC,
    "complaint_ack": COMPLAINT_ACK,
    "abuse_warn": ABUSE_WARNING,
    "abuse_block": ABUSE_BLOCK,
    "link_ok": LINK_OK,
    "link_fail": LINK_FAIL,
    "link_rate_limited": LINK_RATE_LIMITED,
}


def render(facts: dict) -> str:
    """يرجّع نص القالب بعد تعبئة الـ placeholders. أي قالب مش موجود = خطأ برمجي (مش رد افتراضي)."""
    kind = facts["kind"]
    if kind == "order_status":
        o = facts["order"]
        parts = [ORDER_BY_STATUS[o.get("status_code") or o["status"]]]
        if o.get("late"):
            parts.append(ORDER_LATE)
        if facts.get("asked_total") and o.get("total") is not None:
            parts.append(ORDER_TOTAL)
        text = " ".join(parts)
    elif kind == "policy":
        text = POLICY_ANSWER
    elif kind == "refund_pending":
        text = REFUND_PENDING if facts.get("order") else REFUND_PENDING_NO_ORDER
    elif kind == "refund_status":
        st = (facts.get("refund") or {}).get("state")
        text = REFUND_STATUS if (facts.get("order") and st not in (None, "none")) else REFUND_STATUS_NONE
    elif kind == "smalltalk":
        text = GREETING if (facts.get("smalltalk") or {}).get("type") == "greeting" else SMALLTALK
    elif kind in BY_KIND:
        text = BY_KIND[kind]
    else:
        raise KeyError(f"no fallback for kind={kind}")
    out = F.fill(text, facts)
    if facts.get("tone") == "angry" and kind in ("order_status", "policy", "not_found_order", "not_found_policy"):
        out = TONE_ANGER_PREFIX + " " + out
    return out


def approved(order_id: str) -> str:
    return APPROVED.replace("{order.id}", order_id)


def rejected(order_id: str) -> str:
    return REJECTED.replace("{order.id}", order_id)


def nudge(order_id: str) -> str:
    return NUDGE.replace("{order.id}", order_id)

LINK_AMBIGUOUS = "في أكتر من حساب بالأرقام دي. ابعت رقم الموبايل كامل ومعاه السر: /link رقم الموبايل السر"
