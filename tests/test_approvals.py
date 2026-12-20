"""بوابة الموافقة: التوكن، الـ idempotency، القفل، السباق، والـ sweep."""
import threading

import pytest

from app import approvals, config, contract_net, db, graph, mech


def open_request(user="t-user", text="عايز أرجّع الفلوس بتاعة ORD-1001", cust="C1"):
    db.set_session(user, cust)
    return graph.handle_message(user, text)["state"]["approval_ids"][0]


def refunds():
    con = db.rw()
    try:
        return con.scalar("SELECT COUNT(*) FROM refunds", (), 0)
    finally:
        con.close()


def test_approve_executes_once_and_second_attempt_fails():
    aid = open_request()
    assert approvals.decide(aid, "approve", "rev")["status"] == "executed"
    assert refunds() == 1
    with pytest.raises(approvals.ApprovalError):
        approvals.decide(aid, "approve", "rev")
    assert refunds() == 1


def test_forged_token_is_refused():
    aid = open_request()
    with pytest.raises(approvals.ApprovalError):
        approvals.execute_refund(aid, "deadbeef")
    assert refunds() == 0


def test_execute_before_approval_is_refused():
    aid = open_request()
    with pytest.raises(approvals.ApprovalError):
        approvals.execute_refund(aid, approvals._sign(aid, "ORD-1001", 450, 1))
    assert refunds() == 0


def test_reject_never_executes():
    aid = open_request()
    assert approvals.decide(aid, "reject", "rev", "مش مؤهل")["status"] == "rejected"
    assert refunds() == 0


def test_discount_requires_an_amount():
    aid = open_request(text="عايز خصم على ORD-1003")
    with pytest.raises(approvals.ApprovalError):
        approvals.decide(aid, "approve", "rev")
    approvals.decide(aid, "approve", "rev", amount=50)
    con = db.rw()
    try:
        assert con.scalar("SELECT amount FROM refunds", (), 0) == 50
    finally:
        con.close()


def test_idempotency_key_blocks_second_execution():
    aid = open_request()
    approvals.decide(aid, "approve", "rev")
    con = db.rw()
    try:
        d = con.one("SELECT id, amount FROM decisions WHERE approval_id=?", (aid,))
    finally:
        con.close()
    token = approvals._sign(aid, "ORD-1001", d["amount"], d["id"])
    assert approvals.execute_refund(aid, token) is False
    assert refunds() == 1


def test_concurrent_approvals_produce_one_execution():
    aid = open_request()
    results, errors = [], []

    def worker():
        try:
            results.append(approvals.decide(aid, "approve", "rev")["status"])
        except Exception as e:
            errors.append(type(e).__name__)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("executed") == 1 and refunds() == 1


def test_sweep_nudges_once():
    aid = open_request()
    con = db.rw()
    try:
        con.execute("UPDATE approvals SET created_at='2020-01-01T00:00:00Z' WHERE id=?", (aid,))
    finally:
        con.close()
    assert approvals.sweep(24) == 1
    assert approvals.sweep(24) == 0
    assert any(m["kind"] == "nudge" for m in approvals.drain_outbox("t-user"))


def test_vcg_ranks_by_value_and_charges_opportunity_cost():
    for order in ("ORD-1001", "ORD-1002", "ORD-1003"):
        open_request(text=f"عايز أرجّع الفلوس بتاعة {order}")
    q = approvals.queue()
    winners = sorted(i["value"] for i in q["items"] if i["slot"])
    assert q["slots"] == config.REVIEW_SLOTS and winners == [450.0, 1250.0]
    assert all(i["price"] == 320 for i in q["items"] if i["slot"])


def test_vcg_unit():
    winners, pay = mech.vcg({"a": 100, "b": 50, "c": 10}, 1)
    assert winners == ["a"] and pay["a"] == 50


def test_contract_net_awards_auto_only_above_threshold():
    assert contract_net.award({"order_query": 0.80})[0] == ["escalate"]
    assert contract_net.award({"order_query": 0.95})[0] == ["order"]
    assert contract_net.award({"order_query": 0.9, "refund": 1.0})[0] == ["order", "money"]


def test_decision_is_audited():
    aid = open_request()
    approvals.decide(aid, "approve", "rev")
    con = db.rw()
    try:
        n = con.scalar("SELECT COUNT(*) FROM audit_log WHERE action='approval_approve'", (), 0)
    finally:
        con.close()
    assert n == 1
