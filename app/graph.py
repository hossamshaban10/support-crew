"""LangGraph: مين بيتنادى وبأي ترتيب. التنفيذ الحقيقي (فلوس) برّه الـ graph، في approvals.py.

الحالة (State) بتحمل حقائق مش نصوص: كل وكيل بيضيف facts، والـ Writer بيحوّلها لرد.
"""
import json
import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import agents, config, db, fallback, guards, llm
from . import facts as F
from .tracing import Trace


class State(TypedDict, total=False):
    user_id: str
    customer_id: Any
    conv_id: str
    text: str
    masked_text: str
    pii_map: dict
    injection: bool
    intents: list
    plan: list
    done: list
    escalate_reason: str
    facts: dict
    evidence_texts: list
    tool_calls: list
    approval_ids: list
    draft: str
    source: str
    attempts: int
    critic: dict
    numbers_bad: list
    escalated: bool
    reply: str
    problems: list
    trace: Any
    last_order_id: Any
    last_intents: list
    history: list
    fallback_used: bool


# ---------------------------------------------------------------- nodes
def input_guard(s: State):
    masked, mapping = guards.mask_pii(s["text"])
    inj, why = guards.detect_injection(s["text"])
    s["trace"].span("input_guard", masked_text=masked, pii_masked=sorted(mapping.keys()),
                    injection=inj, injection_reason=why)
    facts = s.get("facts") or {}
    if inj:
        agents.set_kind(facts, "injection")
    return {"masked_text": masked, "pii_map": mapping, "injection": inj, "facts": facts}


def supervisor(s: State):
    return agents.supervisor(s)


def order(s: State):
    return agents.order_agent(s)


def policy(s: State):
    return agents.policy_agent(s)


def money(s: State):
    return agents.money_agent(s)


def identity(s: State):
    return agents.identity_agent(s)


def abuse(s: State):
    return agents.abuse_agent(s)


def escalate(s: State):
    return agents.escalate_agent(s)


def writer(s: State):
    return agents.writer(s)


def critic(s: State):
    return agents.critic(s)


def fail(s: State):
    """الـ Writer والـ Critic فشلوا بعد المحاولات: رد احتياطي واضح + تصعيد لإنسان."""
    upd = agents.escalate_agent(s, reason=f"critic_failed:{s['critic'].get('issues')}")
    facts = upd.get("facts") or s["facts"]
    try:
        safe = fallback.render(facts)
    except Exception:
        safe = fallback.ESCALATED
    return {**upd, "draft": safe, "source": "fallback", "fallback_used": True}


def finish(s: State):
    draft = (s.get("draft") or "").strip()
    fallback_used = bool(s.get("fallback_used"))
    if not draft:
        try:
            draft = fallback.render(s["facts"])
        except Exception:
            draft = fallback.ESCALATED
        fallback_used = True
    final, problems = guards.output_guard(draft, s["pii_map"], config.MAX_REPLY_CHARS)
    if problems:
        s["trace"].span("output_guard", blocked=problems)
        final, fallback_used = fallback.ESCALATED, True
    else:
        s["trace"].span("output_guard", ok=True)
    s["trace"].span("reply", text=final, kind=(s.get("facts") or {}).get("kind"),
                    fallback=fallback_used, history_turns=len(s.get("history") or []))
    return {"reply": final, "problems": problems, "fallback_used": fallback_used}


# ---------------------------------------------------------------- routing
def after_guard(s: State):
    return "finish" if s["injection"] else "supervisor"


def next_step(s: State):
    for step in s["plan"]:
        if step not in s["done"]:
            return step
    return "writer"


def after_critic(s: State):
    if s["critic"]["pass"]:
        return "finish"
    retry = s["attempts"] <= config.MAX_CRITIC_RETRIES
    s["trace"].span("bdi_reconsider", attempt=s["attempts"],
                    decision="retry_writer" if retry else "drop_intention_and_escalate",
                    issues=s["critic"].get("issues"))
    return "writer" if retry else "fail"


def build():
    g = StateGraph(State)
    for name, fn in [("input_guard", input_guard), ("supervisor", supervisor), ("order", order),
                     ("policy", policy), ("money", money), ("identity", identity), ("abuse", abuse),
                     ("escalate", escalate), ("writer", writer), ("critic", critic),
                     ("fail", fail), ("finish", finish)]:
        g.add_node(name, fn)
    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", after_guard, {"finish": "finish", "supervisor": "supervisor"})
    steps = {k: k for k in ["order", "policy", "money", "identity", "abuse", "escalate", "writer"]}
    for n in ["supervisor", "order", "policy", "money", "identity", "abuse", "escalate"]:
        g.add_conditional_edges(n, next_step, steps)
    g.add_edge("writer", "critic")
    g.add_conditional_edges("critic", after_critic, {"finish": "finish", "writer": "writer", "fail": "fail"})
    g.add_edge("fail", "finish")
    g.add_edge("finish", END)
    return g.compile()


_graph = None


# ---------------------------------------------------------------- الربط والحساب
def _norm_phone(raw: str) -> str:
    p = guards.norm_digits(raw or "").strip().replace(" ", "").replace("-", "")
    if p.startswith("+20"):
        p = "0" + p[3:]
    elif p.startswith("0020"):
        p = "0" + p[4:]
    elif p.startswith("20") and len(p) == 12:
        p = "0" + p[2:]
    return p


def quick_link(user_id: str, digits: str):
    """ربط سريع للديمو: 4 أرقام = آخر 4 من الموبايل أو السر. لو أكتر من حساب بيرجع ambiguous."""
    if db.link_attempts_since(user_id, config.LINK_WINDOW_MIN) >= config.LINK_MAX_ATTEMPTS:
        db.audit(user_id, "link_rate_limited")
        return "rate_limited", None
    db.record_link_attempt(user_id)
    d = guards.norm_digits(digits).strip()
    con = db.rw()
    try:
        rows = con.execute("SELECT id FROM customers WHERE phone LIKE ? OR phone_secret4=?", ("%" + d, d)).fetchall()
    finally:
        con.close()
    ids = [r["id"] for r in rows]
    if not ids:
        db.audit(user_id, "link_failed_quick", d)
        return "not_found", None
    if len(ids) > 1:
        db.audit(user_id, "link_ambiguous", d)
        return "ambiguous", None
    db.set_session(user_id, ids[0])
    db.audit(user_id, "link_ok_quick", ids[0])
    return "ok", ids[0]


def link_account(user_id: str, phone: str, secret4: str) -> str:
    """ربط الحساب: رقم كامل + آخر 4 أرقام من السر التجريبي. محدود بـ 5 محاولات/15 دقيقة."""
    if db.link_attempts_since(user_id, config.LINK_WINDOW_MIN) >= config.LINK_MAX_ATTEMPTS:
        db.audit(user_id, "link_rate_limited")
        return "rate_limited"
    db.record_link_attempt(user_id)
    phone = _norm_phone(phone)
    secret4 = guards.norm_digits(secret4 or "").strip()
    if not re.fullmatch(r"01[0125]\d{8}", phone) or not re.fullmatch(r"\d{4}", secret4):
        return "bad_format"
    con = db.rw()
    try:
        row = con.one("SELECT id FROM customers WHERE phone=? AND phone_secret4=?", (phone, secret4))
    finally:
        con.close()
    if row is None:
        db.audit(user_id, "link_failed", phone[-4:])
        return "not_found"
    db.set_session(user_id, row["id"])
    db.audit(user_id, "link_ok", row["id"])
    return "ok"


def demo_register(user_id: str) -> str:
    """DEMO_AUTO_REGISTER=1: بيعمل عميل تجريبي بأوردرات مولّدة. لازم يتطفي في الإنتاج."""
    if not config.DEMO_AUTO_REGISTER:
        return ""
    cid = "DEMO-" + re.sub(r"\W", "", user_id)[-8:]
    con = db.rw()
    try:
        exists = con.one("SELECT id FROM customers WHERE id=?", (cid,))
        if exists is None:
            con.execute("INSERT INTO customers(id,name,phone,phone_secret4,governorate,created_at) "
                        "VALUES (?,?,?,?,?,?)", (cid, "عميل تجريبي", "00000000000", "0000", "القاهرة", db.now()))
            for i, (oid, status, edate, total) in enumerate([("ORD-1001", "delivered", "2026-11-28", 450),
                                                            ("ORD-1002", "shipped", "2026-12-10", 1250)]):
                digits = re.sub(r"[^0-9]", "", user_id)[-5:] or "00000"
                new_id = "ORD-9" + digits + str(i)
                con.execute("INSERT INTO orders(id,customer_id,status,placed_at,event_date,total,payment_method) "
                            "VALUES (?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING",
                            (new_id, cid, status, "2026-11-25T10:00:00Z", edate, total, "cod"))
    finally:
        con.close()
    db.set_session(user_id, cid)
    return cid


def customer_of(user_id: str):
    s = db.get_session(user_id)
    return s["customer_id"] if s else None


def customer_name(customer_id: str) -> str:
    if not customer_id:
        return ""
    con = db.ro()
    try:
        r = con.one("SELECT name FROM customers WHERE id=?", (customer_id,))
    finally:
        con.close()
    return (r["name"].split()[0] if r and r["name"] else "")


def _last_intents(sess: dict):
    raw = (sess or {}).get("last_intents")
    if not raw:
        return []
    try:
        return [str(x) for x in json.loads(raw)]
    except Exception:
        return []


_LINK_CMD = re.compile(r"^/link(?:\s+(.*))?$", re.IGNORECASE)


def handle_message(user_id: str, text: str) -> dict:
    global _graph
    db.ensure_ready()
    if _graph is None:
        _graph = build()

    m = _LINK_CMD.match(text.strip())
    if m:
        parts = (m.group(1) or "").split()
        if len(parts) == 1 and config.QUICK_LINK and re.fullmatch(r"\d{4}", guards.norm_digits(parts[0])):
            status, cid = quick_link(user_id, parts[0])
            reply = {"ok": fallback.LINK_OK, "ambiguous": fallback.LINK_AMBIGUOUS,
                     "not_found": fallback.LINK_FAIL, "bad_format": fallback.LINK_FAIL,
                     "rate_limited": fallback.LINK_RATE_LIMITED}.get(status, fallback.LINK_FAIL)
            return {"reply": reply, "conv_id": None, "state": {"link": status, "customer_id": cid},
                    "fallback_used": True, "kind": f"link_{status}"}
        if len(parts) < 2:
            return {"reply": fallback.LINK_FAIL, "conv_id": None, "state": {}, "fallback_used": True, "kind": "link_fail"}
        status = link_account(user_id, parts[0], parts[1])
        reply = {"ok": fallback.LINK_OK, "not_found": fallback.LINK_FAIL, "bad_format": fallback.LINK_FAIL,
                 "rate_limited": fallback.LINK_RATE_LIMITED}[status]
        return {"reply": reply, "conv_id": None, "state": {"link": status}, "fallback_used": True,
                "kind": f"link_{status}"}

    sess = db.get_session(user_id) or {}
    if not sess.get("customer_id") and config.DEMO_AUTO_REGISTER:
        cid = demo_register(user_id)
        if cid:
            sess = db.get_session(user_id) or {}

    trace = Trace(user_id)
    history = db.recent_turns(user_id, config.MEMORY_TURNS)
    tone = guards.detect_tone(text)
    facts = F.build("", customer={"first_name": customer_name(sess.get("customer_id"))} if sess.get("customer_id") else None,
                    tone=tone, asked_total=guards.asks_total(text))
    facts["kind"] = None
    init: State = {
        "user_id": user_id, "customer_id": sess.get("customer_id"), "last_order_id": sess.get("last_order_id"),
        "last_intents": _last_intents(sess), "history": history, "conv_id": trace.conv_id, "text": text,
        "intents": [], "plan": [], "done": [], "escalate_reason": "", "facts": facts, "evidence_texts": [],
        "tool_calls": [], "approval_ids": [], "draft": "", "source": "", "attempts": 0, "critic": {},
        "numbers_bad": [], "escalated": False, "reply": "", "problems": [], "trace": trace,
        "fallback_used": False,
    }
    out = _graph.invoke(init)
    trace.save()
    db.append_turn(user_id, trace.conv_id, "user", out.get("masked_text") or text)
    db.append_turn(user_id, trace.conv_id, "assistant", out["reply"], fallback=bool(out.get("fallback_used")))
    names = [i["name"] for i in out.get("intents", []) if i["name"] in ("order_query", "policy", "refund")]
    if names:
        db.set_last_intents(user_id, names)
    if tone:
        db.set_tone(user_id, tone)
    return {"reply": out["reply"], "conv_id": trace.conv_id, "state": out,
            "fallback_used": bool(out.get("fallback_used")), "kind": (out.get("facts") or {}).get("kind")}
