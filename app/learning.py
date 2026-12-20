"""المحاضرة 1 (Learning agent) + المحاضرة 4 (لعبة الفحص).

عنصر التعلّم: قرارات المشرف (رفض/موافقة) → تقدير احتمال الاحتيال f̂ لكل عميل (Beta posterior)،
بيبدأ من الحالات التاريخية الستين اللي في القاعدة (historical_cases).
عنصر الأداء: قاعدة الـ indifference من لعبة الفحص: التحقق العميق مجدي لما f̂ ≥ c / L
(c = تكلفة التحقق، L = قيمة الطلب). والمسار السريع بيتعمله تدقيق عشوائي بنسبة ثابتة معلنة (Stackelberg).
"""
import hashlib

from . import config, db
from .labels import LEARNING_NOTES


def _u(approval_id) -> float:
    """عشوائي قابل للتكرار (نفس الطلب = نفس القرار) — مهم للـ audit trail."""
    h = hashlib.sha256(f"audit-{approval_id}".encode()).hexdigest()[:8]
    return int(h, 16) / 2 ** 32


def assess(customer_id: str, amount, approval_id) -> dict:
    con = db.rw()
    try:
        live = con.all("SELECT d.decision AS decision FROM decisions d JOIN approvals a ON a.id=d.approval_id "
                       "WHERE a.customer_id=?", (customer_id,))
        hist = con.all("SELECT decision FROM historical_cases WHERE customer_id=?", (customer_id,))
    finally:
        con.close()
    tot = len(live) + len(hist)
    rej = sum(1 for r in live if r["decision"] == "reject") + sum(1 for r in hist if r["decision"] == "reject")
    a, b = config.FRAUD_PRIOR
    f_hat = (rej + a) / (tot + a + b)
    L = float(amount) if amount else 500.0
    thr = config.VERIFY_COST / L
    deep = f_hat >= thr
    audit = (not deep) and _u(approval_id) < config.AUDIT_PROB
    rel = LEARNING_NOTES["deep"] if deep else LEARNING_NOTES["fast"]
    note = LEARNING_NOTES["note"].format(f=f_hat, rel=rel, thr=thr)
    if audit:
        note += " " + LEARNING_NOTES["audit"]
    return {"level": "deep" if deep else "fast", "audit": bool(audit), "f_hat": round(f_hat, 4),
            "threshold": round(thr, 4), "history": {"decisions": tot, "rejected": rej,
                                                    "live": len(live), "historical": len(hist)},
            "note": note}
