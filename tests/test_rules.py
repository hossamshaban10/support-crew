"""فحوصات على المشروع نفسه: مفيش ردود جاهزة بره fallback، والملفات المطلوبة موجودة."""
from pathlib import Path

from app import config, fallback


def test_no_hardcoded_replies_outside_fallback():
    import eval.lint_replies as lint
    assert lint.main() == 0


def test_fallback_templates_are_filled_from_facts():
    facts = {"kind": "order_status", "tone": "neutral", "asked_total": True,
             "order": {"id": "ORD-1002", "status": "في الطريق", "status_code": "shipped",
                       "eta": "10 ديسمبر", "eta_ar": "10 ديسمبر", "total": 1250}}
    text = fallback.render(facts)
    assert "ORD-1002" in text and "10 ديسمبر" in text and "1250" in text


def test_fallback_has_no_literal_digits():
    import re
    for name in dir(fallback):
        value = getattr(fallback, name)
        if name.isupper() and isinstance(value, str):
            assert not re.search(r"\d", value.replace("{order.total}", "")), name


def test_required_files_exist():
    root = config.ROOT
    for rel in ("api/index.py", "vercel.json", "requirements.txt", "README.md",
                "static/chat.html", "static/review.html", "data/schema.sql",
                "eval/cases.jsonl", "eval/rag_cases.jsonl"):
        assert (root / rel).exists(), rel


def test_eval_suite_has_at_least_200_cases():
    lines = (config.ROOT / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    assert len([l for l in lines if l.strip()]) >= 200

def test_late_order_facts_and_fallback():
    """الميعاد عدّى + لسه مش مسلّم = متأخر: الحقائق بتقولها، والقالب بيعرض التصعيد."""
    from app import db, facts as F, tools
    db.set_session("t-late", "C1")
    r = tools.get_order_status("ORD-1002", session_customer_id="C1")
    assert r["found"] and r["status"] == "shipped" and r["late"] is True
    assert r["days_late"] >= 1 and "متأخر" in r["late_ar"]
    f = F.build("order_status", order=F.order_fact(r))
    assert "{order.late_ar}" in F.required(f) and "{order.escalation}" in F.required(f)
    text = fallback.render(f)
    assert "متأخر" in text and "أقدر" in text and r["eta_ar"] in text


def test_delivered_and_cancelled_are_never_late():
    from app import db, tools
    db.set_session("t-late", "C1")
    delivered = tools.get_order_status("ORD-1001", session_customer_id="C1")
    assert delivered["late"] is False and delivered["days_late"] == 0
    cancelled = tools.get_order_status("ORD-1005", session_customer_id="C2")
    assert cancelled["late"] is False


def test_future_eta_is_not_late():
    from app import tools
    # ميعاد النهاردة أو بعده = مش متأخر، حتى لو الحالة لسه مفتوحة
    assert tools.late_fields("shipped", "2999-01-01")["late"] is False
    assert tools.late_fields("shipped", "2000-01-01")["late"] is True
    assert tools.late_fields("delivered", "2000-01-01")["late"] is False
