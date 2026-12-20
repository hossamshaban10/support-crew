"""بوابة الموافقة والتنفيذ — الجزء الوحيد اللي بيحرّك فلوس، ومفيش أي Agent بيستورده.

- التنفيذ مبيتمش غير بتوكن HMAC بيتولّد لحظة قرار المشرف.
- idempotency key UNIQUE بيمنع الاسترجاع مرتين لو الزرار اتضغط مرتين أو الاتنين اتنفذوا مع بعض.
- القرار جوه معاملة واحدة مع قفل صف (SELECT … FOR UPDATE في Postgres، BEGIN IMMEDIATE في SQLite).
- sweep(): مبادرة (proactiveness): تنبيه لو طلب فضل معلّق أكتر من timeout.
"""
import datetime
import hashlib
import hmac
import json

from . import config, db, fallback, learning, mech, notify

PROVISIONAL = fallback.REFUND_PENDING_NO_ORDER
APPROVED_MSG = fallback.APPROVED
REJECTED_MSG = fallback.REJECTED
NUDGE_MSG = fallback.NUDGE


class ApprovalError(Exception):
    pass


def _sign(approval_id, order_id, amount, decision_id) -> str:
    msg = f"{approval_id}|{order_id}|{amount}|{decision_id}".encode()
    return hmac.new(config.APPROVAL_SECRET.encode(), msg, hashlib.sha256).hexdigest()


def create_approval(conv_id, user_id, customer_id, order_id, kind, amount):
    """يفتح طلب موافقة (مرة واحدة لكل أوردر+نوع لو لسه معلّق). المبلغ جاي من القاعدة."""
    con = db.rw()
    try:
        row = con.one("SELECT id FROM approvals WHERE order_id=? AND kind=? AND status='pending'", (order_id, kind))
        if row:
            return row["id"], False
        proposal = json.dumps({"order_id": order_id, "kind": kind, "amount": amount}, ensure_ascii=False)
        aid = con.execute(
            "INSERT INTO approvals(conv_id,user_id,customer_id,order_id,kind,amount,proposal,created_at) "
            "VALUES (?,?,?,?,?,?,?,?) RETURNING id",
            (conv_id, user_id, customer_id, order_id, kind, amount, proposal, db.now())).fetchone()["id"]
    finally:
        con.close()
    risk = learning.assess(customer_id, amount, aid)
    con = db.rw()
    try:
        con.execute("UPDATE approvals SET risk=? WHERE id=?", (json.dumps(risk, ensure_ascii=False), aid))
    finally:
        con.close()
    db.audit("system", "approval_created", str(aid), {"order_id": order_id, "kind": kind, "amount": amount})
    return aid, True


def _row(r) -> dict:
    d = dict(r)
    d["risk"] = json.loads(d["risk"]) if d.get("risk") else None
    return d


def list_approvals(status="pending"):
    con = db.rw()
    try:
        rows = con.all("SELECT * FROM approvals WHERE status=? ORDER BY id", (status,))
    finally:
        con.close()
    return [_row(r) for r in rows]


def queue():
    """ترتيب المراجعة بـ VCG: القيمة من القاعدة (المبلغ)، والمقاعد محدودة (REVIEW_SLOTS)."""
    items = list_approvals("pending")
    values = {str(a["id"]): float(a["amount"] or 100) for a in items}
    if not values:
        return {"slots": config.REVIEW_SLOTS, "items": []}
    winners, pay = mech.vcg(values, config.REVIEW_SLOTS)
    out = [{"id": a["id"], "value": values[str(a["id"])], "slot": str(a["id"]) in winners,
            "price": pay[str(a["id"])], "order_id": a["order_id"], "kind": a["kind"],
            "risk": a["risk"]} for a in items]
    out.sort(key=lambda x: (-x["value"], x["id"]))
    return {"slots": config.REVIEW_SLOTS, "items": out}


def decide(approval_id: int, decision: str, reviewer: str, reason: str = "", amount=None):
    """approve | reject. (تعديل المبلغ = approve مع amount.) كله في معاملة واحدة."""
    if decision not in ("approve", "reject"):
        raise ApprovalError("decision لازم تكون approve أو reject")
    con = db.rw()
    try:
        con.begin()
        a = con.execute("SELECT * FROM approvals WHERE id=? FOR UPDATE", (approval_id,)).fetchone()
        a = dict(a) if a is not None else None
        if a is None:
            raise ApprovalError("الطلب مش موجود")
        if a["status"] != "pending":
            raise ApprovalError(f"الطلب اتقرر فيه قبل كده ({a['status']})")
        final_amount = amount if amount is not None else a["amount"]
        if decision == "approve" and (final_amount is None or int(final_amount) <= 0):
            raise ApprovalError("لازم تحدد مبلغ أكبر من صفر قبل الموافقة")
        decision_id = con.execute(
            "INSERT INTO decisions(approval_id,decision,reviewer,reason,proposal_snapshot,amount,decided_at) "
            "VALUES (?,?,?,?,?,?,?) RETURNING id",
            (approval_id, decision, reviewer, reason, a["proposal"], final_amount, db.now())).fetchone()["id"]
        status = "approved" if decision == "approve" else "rejected"
        con.execute("UPDATE approvals SET status=?, decided_by=?, decided_at=?, reason=?, amount=? WHERE id=?",
                    (status, reviewer, db.now(), reason, final_amount, approval_id))
        token = _sign(approval_id, a["order_id"], final_amount, decision_id) if decision == "approve" else None
        msg = (fallback.approved(a["order_id"]) if decision == "approve" else fallback.rejected(a["order_id"]))
        out_id = con.execute("INSERT INTO outbox(user_id,text,kind,created_at) VALUES (?,?,?,?) RETURNING id",
                             (a["user_id"], msg, "decision", db.now())).fetchone()["id"]
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    db.audit(reviewer, f"approval_{decision}", str(approval_id),
             {"amount": final_amount, "reason": reason, "user_id": a["user_id"]})
    executed = execute_refund(approval_id, token) if token else False
    if notify.push(a["user_id"], msg):
        c2 = db.rw()
        try:
            c2.execute("UPDATE outbox SET sent=1 WHERE id=?", (out_id,))
        finally:
            c2.close()
    return {"approval_id": approval_id, "status": "executed" if executed else status}


def execute_refund(approval_id: int, token: str) -> bool:
    """بتتنفّذ بس بتوكن HMAC صحيح ومرة واحدة. ترجّع True لو اتنفذت فعلاً دلوقتي."""
    con = db.rw()
    try:
        con.begin()
        a = con.execute("SELECT * FROM approvals WHERE id=? FOR UPDATE", (approval_id,)).fetchone()
        a = dict(a) if a is not None else None
        d = con.execute("SELECT * FROM decisions WHERE approval_id=? AND decision='approve' ORDER BY id DESC",
                        (approval_id,)).fetchone()
        d = dict(d) if d is not None else None
        if a is None or d is None or a["status"] not in ("approved", "executed"):
            raise ApprovalError("مفيش موافقة صالحة للتنفيذ")
        expected = _sign(approval_id, a["order_id"], d["amount"], d["id"])
        if not hmac.compare_digest(expected, token or ""):
            raise ApprovalError("توكن غير صالح")
        cur = con.execute(
            "INSERT INTO refunds(approval_id,order_id,amount,idempotency_key,executed_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT (idempotency_key) DO NOTHING",
            (approval_id, a["order_id"], d["amount"], f"refund-{approval_id}", db.now()))
        done = cur.rowcount == 1
        con.execute("UPDATE approvals SET status='executed' WHERE id=?", (approval_id,))
        con.commit()
        if done:
            db.audit("system", "refund_executed", str(approval_id), {"amount": d["amount"], "order_id": a["order_id"]})
        return done
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def drain_outbox(user_id=None):
    con = db.rw()
    try:
        q, args = "SELECT id,user_id,text,kind,created_at FROM outbox WHERE sent=0", ()
        if user_id is not None:
            q, args = q + " AND user_id=?", (user_id,)
        rows = con.all(q + " ORDER BY id", args)
        for r in rows:
            con.execute("UPDATE outbox SET sent=1 WHERE id=?", (r["id"],))
    finally:
        con.close()
    return rows


def sweep(hours=None) -> int:
    """مبادرة: أي طلب معلّق أكتر من timeout → تصعيد للمشرف + تنبيه للعميل (مرة واحدة، idempotent)."""
    hours = config.APPROVAL_TIMEOUT_HOURS if hours is None else hours
    cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    con = db.rw()
    n = 0
    try:
        rows = con.all("SELECT * FROM approvals WHERE status='pending' AND COALESCE(nudged,0)=0 AND created_at < ?",
                       (cutoff,))
        for a in rows:
            msg = fallback.nudge(a["order_id"])
            cur = con.execute("UPDATE approvals SET nudged=1 WHERE id=? AND COALESCE(nudged,0)=0", (a["id"],))
            if cur.rowcount != 1:
                continue
            con.execute("INSERT INTO escalations(conv_id,user_id,reason,summary,created_at) VALUES (?,?,?,?,?)",
                        (a["conv_id"], a["user_id"], "approval_timeout",
                         f"طلب #{a['id']} على {a['order_id']} معلّق أكتر من {hours} ساعة", db.now()))
            con.execute("INSERT INTO outbox(user_id,text,kind,created_at) VALUES (?,?,?,?)",
                        (a["user_id"], msg, "nudge", db.now()))
            notify.push(a["user_id"], msg)
            n += 1
    finally:
        con.close()
    return n
