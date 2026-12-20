"""حزمة الحقائق (facts payload) — العقد بين الوكلاء والـ Writer.

كل وكيل بيرجّع حقائق منظمة، مش نصوص. الـ Writer بيكتب صياغة فيها placeholders
زي {order.status} و {order.eta}، والكود هو اللي بيحط القيم. يعني:
- الأرقام والتواريخ والأحوال مصدرها الأدوات/السياسات، مش الموديل.
- الـ Writer ممنوع يكتب أي رقم بنفسه (فاحص في agents.writer بيرفض أي draft فيه digit).
"""
import re

PLACEHOLDER_RX = re.compile(r"\{([a-z_]+)\.([a-z_0-9]+)\}")


class FactError(KeyError):
    pass


def order_fact(res: dict) -> dict:
    return {
        "id": res["id"],
        "status": res["status_ar"],          # القيمة المعروضة (عربي)
        "status_ar": res["status_ar"],
        "status_code": res["status"],        # الكود الداخلي (shipped/delivered/...)

        "eta": res.get("eta_ar") or "",
        "eta_ar": res.get("eta_ar") or "",
        "placed": res.get("placed_ar") or "",
        "placed_ar": res.get("placed_ar") or "",
        "total": res.get("total"),
        "items_count": len(res.get("items") or []),

        # التأخير: الكود بيحسبه (الميعاد المتوقع عدّى والاوردر لسه مش مسلّم)، مش الموديل
        "late": bool(res.get("late")),
        "days_late": res.get("days_late") or 0,
        "late_ar": res.get("late_ar") or "",
        "escalation": res.get("escalation_ar") or "",
    }


def policy_fact(row: dict, quote: str) -> dict:
    return {"quote": quote, "title": row["title"], "chunk_id": row["id"]}


def refund_fact(kind: str, amount, approval_id, state: str = "pending_human_review") -> dict:
    return {"kind": kind, "amount": amount, "approval_id": approval_id,
            "state": state, "state_ar": "قيد المراجعة" if state == "pending_human_review" else state}


def build(kind: str, **parts) -> dict:
    facts = {"kind": kind, "customer": parts.pop("customer", None), "order": None, "policy": None,
             "refund": None, "notes": parts.pop("notes", []), "asked_total": bool(parts.pop("asked_total", False)),
             "tone": parts.pop("tone", "neutral")}
    facts.update(parts)
    return facts


def get_path(facts: dict, group: str, key: str):
    node = facts.get(group)
    if not isinstance(node, dict) or key not in node:
        raise FactError(f"{{{group}.{key}}}")
    return node[key]


def fill(text: str, facts: dict) -> str:
    """يستبدل كل placeholder بقيمته. أي placeholder مش موجود = خطأ (مش بنسيب {..} تطلع للعميل)."""
    def sub(m):
        val = get_path(facts, m.group(1), m.group(2))
        if val is None:
            raise FactError(m.group(0))
        return str(val)
    out = PLACEHOLDER_RX.sub(sub, text or "")
    if "{" in out and "}" in out:
        raise FactError("unfilled_placeholder")
    return out


def placeholders_in(text: str):
    return {f"{{{a}.{b}}}" for a, b in PLACEHOLDER_RX.findall(text or "")}


def required(facts: dict) -> set:
    """الـ placeholders اللي أي رد لازم يحتويها (وإلا الرد ناقص حتى لو أمين)."""
    kind = facts["kind"]
    req = set()
    o = facts.get("order")
    if kind == "order_status" and o:
        req.add("{order.status}")
        if o.get("eta_ar") or o.get("eta"):
            req.add("{order.eta}")
        if facts.get("asked_total") and o.get("total") is not None:
            req.add("{order.total}")
        if o.get("late"):
            # أوردر متأخر لازم يقول إنه متأخر ويعرض التصعيد — مش اختياري في الصياغة
            req.add("{order.late_ar}")
            req.add("{order.escalation}")
    if kind == "policy" and facts.get("policy"):
        req.add("{policy.quote}")
    if kind == "refund_pending" and facts.get("refund"):
        req.add("{refund.state_ar}")
        if facts.get("order"):
            req.add("{order.id}")
    if kind == "refund_status" and facts.get("refund") and facts["refund"].get("state") not in (None, "none"):
        req.add("{refund.state_ar}")
        if facts.get("order"):
            req.add("{order.id}")
    return req


def evidence(facts: dict) -> list:
    """كل نص بيحتوي قيمة مسموحة للرد (بتستخدمها فحوصات الأرقام كمرجع)."""
    out = []
    for key in ("order", "policy", "refund", "customer", "identity"):
        node = facts.get(key)
        if isinstance(node, dict):
            out += [str(v) for v in node.values() if isinstance(v, (str, int, float))]
    out += [str(n) for n in (facts.get("notes") or [])]
    return out


def values(facts: dict) -> dict:
    """القيم اللي الـ Writer يقدر يستخدمها (للعرض في الـ prompt)."""
    out = {}
    for key in ("order", "policy", "refund", "customer"):
        if isinstance(facts.get(key), dict):
            out[key] = facts[key]
    return out
