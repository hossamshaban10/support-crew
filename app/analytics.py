"""إحصائيات لوحة المراجعة: نسبة الأتمتة، الموافقات، أسباب التصعيد، النوايا، الـ Critic، الأداء، الفلوس."""
import json
from collections import Counter

from . import db


def compute(limit: int = 500) -> dict:
    con = db.rw()
    try:
        traces = con.all("SELECT data FROM traces ORDER BY created_at DESC LIMIT ?", (limit,))
        esc = con.all("SELECT reason FROM escalations")
        ap = con.all("SELECT status, COUNT(*) AS n FROM approvals GROUP BY status")
        ref = con.one("SELECT COALESCE(SUM(amount),0) AS s, COUNT(*) AS n FROM refunds") or {"s": 0, "n": 0}
        dec = con.all("SELECT decision, COUNT(*) AS n FROM decisions GROUP BY decision")
        turns = con.one("SELECT COUNT(*) AS n, COALESCE(SUM(fallback),0) AS fb FROM conversation_turns WHERE role='assistant'")
    finally:
        con.close()
    total = auto = blocked = 0
    scores, lat, intents = [], [], Counter()
    for r in traces:
        d = json.loads(r["data"])
        total += 1
        names = {s["name"] for s in d["spans"]}
        if any(s["name"] == "input_guard" and s.get("injection") for s in d["spans"]):
            blocked += 1
        elif not ({"escalation", "approval_gate"} & names):
            auto += 1
        if "critic_overall" in d["scores"]:
            scores.append(d["scores"]["critic_overall"])
        lat.append(max((s.get("t", 0) for s in d["spans"]), default=0))
        for s in d["spans"]:
            if s["name"] == "supervisor":
                for k in (s.get("intents") or {}):
                    intents[k] += 1
    dec_map = {r["decision"]: r["n"] for r in dec}
    approved, rejected = dec_map.get("approve", 0), dec_map.get("reject", 0)
    replies = (turns or {}).get("n", 0) or 0
    return {
        "conversations": total,
        "automation_rate": round(auto / total, 3) if total else None,
        "injection_blocked": blocked,
        "avg_critic": round(sum(scores) / len(scores), 3) if scores else None,
        "avg_latency_s": round(sum(lat) / len(lat), 2) if lat else None,
        "escalations": dict(Counter((r["reason"] or "unspecified").split(":")[0] for r in esc)),
        "approvals": {r["status"]: r["n"] for r in ap},
        "approval_rate": round(approved / (approved + rejected), 3) if (approved + rejected) else None,
        "refunded_total": int(ref["s"] or 0), "refunds": int(ref["n"] or 0),
        "intents": dict(intents),
        "replies": int(replies),
        "fallback_replies": int((turns or {}).get("fb", 0) or 0),
        "fallback_rate": round((turns or {}).get("fb", 0) / replies, 3) if replies else None,
    }
