"""نصوص غير موجّهة للعميل: تسميات للوحة المراجعة، رسائل أخطاء الـ API، ملاحظات الـ trace.

الملف ده مستثنى من فاحص eval/lint_replies.py لأنه مش مسار رد للعميل:
- REFUND_STATE_AR: تسميات حالة الطلب اللي تظهر جوه {refund.state_ar} في قوالب fallback.
- CONTRACT_NET_WHY: سبب الترشيح اللي بيتعرض في timeline المراجعة.
- API_ERRORS: رسائل HTTP errors (مسموح بيها في spec §1 كـ error pages).
"""

# تسميات حقائق يتحكم فيها الكود (بتتحقن في الرد عن طريق facts payload، مش نص حر)
ORDER_STATUS_AR = {"delivered": "اتسلّم", "shipped": "في الطريق", "processing": "بيتجهّز",
                   "delayed": "متأخر", "cancelled": "اتلغى"}
SHIPMENT_EVENT_AR = {"picked_up": "اتسلم لشركة الشحن", "in_transit": "في الطريق",
                     "delivered": "اتسلّم", "delayed": "متأخر", "out_for_delivery": "خرج للتوصيل"}

REFUND_STATE_AR = {"pending": "قيد المراجعة", "approved": "اتوافق عليه",
                   "rejected": "مترفض", "executed": "اتنفذ", "none": "مفيش طلب مسجل"}


# نص التأخير اللي بيتحط في {order.late_ar}. القواعد بتاعت العدد في العربي (مفرد/مثنى/جمع).
def late_ar(days) -> str:
    d = int(days or 0)
    if d <= 0:
        return ""
    if d == 1:
        return "متأخر يوم"
    if d == 2:
        return "متأخر يومين"
    if d <= 10:
        return f"متأخر {d} أيام"
    return f"متأخر {d} يوم"


# عرض التصعيد على عميل أوردره اتأخر. نص بيحطه الكود في {order.escalation}، مش الموديل.
ESCALATION_OFFER = "أقدر أحوّلك لموظف من فريق الدعم يتابع الأوردر معاك"

CONTRACT_NET_WHY = {
    "handoff": "العميل طلب حد بشري",
    "abuse": "سياسة سلوك: تحذير ثم حظر — مش قرار ثقة",
    "other": "رد قصير وتوجيه بدون تصعيد",
    "complaint": "تعاطف وتوجيه بدون تصعيد",
    "money": "أي فلوس = موافقة بشرية دايماً (L كبير)",
    "low_conf": "ثقة أقل من عتبة الرد التلقائي",
}

API_ERRORS = {
    "reviewer_key": "reviewer key مطلوب",
    "cron_secret": "cron secret غير صحيح",
    "key": "مفتاح مطلوب",
    "conv_missing": "المحادثة مش موجودة",
    "trace_missing": "مفيش trace بالمعرف ده",
    "approval_missing": "الطلب مش موجود",
    "approval_decided": "الطلب اتقرر فيه قبل كده",
    "tg_secret": "secret غير صحيح",
    "tg_json": "JSON غير صالح",
}

LEARNING_NOTES = {
    "deep": "أعلى من أو بيساوي",
    "fast": "أقل من",
    "audit": "اتسحب للتدقيق العشوائي.",
    "note": "احتمال الاحتيال المقدّر {f:.1%} {rel} عتبة {thr:.1%} (تكلفة التحقق ÷ قيمة الطلب).",
}
