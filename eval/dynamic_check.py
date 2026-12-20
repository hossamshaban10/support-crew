"""اختبار «الردود ديناميكية»: نفس السؤال 10 مرات.

- في وضع stub (ممثل موديل): اللفظ لازم يتغيّر، والحقائق لازم تفضل واحدة.
- في الوضع offline: الردود هتكون متطابقة (قالب) — وده متوقع ومعلن، والاختبار بيقول كده صراحة.

التشغيل: LLM_PROVIDER=stub python -m eval.dynamic_check
"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("DB_PATH", os.path.join(tempfile.gettempdir(), "support_dynamic.db"))
os.environ["ALLOW_DB_RESET"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db, graph, llm  # noqa: E402

QUESTIONS = [
    ("C1", "فين طلبي ORD-1002؟"),
    ("C1", "الضمان على الموبايلات قد ايه؟"),
    ("C2", "عايز أرجّع الفلوس بتاعة ORD-1004"),
]


def main():
    db.ensure_ready()
    report = {"mode": llm.mode(), "runs": 10, "cases": []}
    for cust, q in QUESTIONS:
        replies, facts = set(), set()
        for _ in range(10):
            db.reset_state()
            db.set_session("dyn", cust)
            out = graph.handle_message("dyn", q)
            replies.add(out["reply"])
            f = out["state"]["facts"] or {}
            stable = {"order": f.get("order"), "policy": f.get("policy"),
                      "refund": {k: v for k, v in (f.get("refund") or {}).items() if k != "approval_id"}}
            facts.add(json.dumps(stable, ensure_ascii=False, sort_keys=True))
        report["cases"].append({"input": q, "unique_replies": len(replies), "unique_facts": len(facts),
                                "fallback": out["fallback_used"], "sample": sorted(replies)[:2]})
    ok = all(c["unique_facts"] == 1 for c in report["cases"])
    if llm.mode() == "stub":
        ok = ok and all(c["unique_replies"] > 1 for c in report["cases"])
    report["pass"] = ok
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
