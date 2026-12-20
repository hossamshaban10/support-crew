"""قاعدة البيانات والبذرة والأدوات (ملكية + قراءة فقط)."""
import inspect

import pytest

from app import db, seedgen, tools


def test_seed_meets_spec_volumes():
    data = seedgen.build()
    assert len(data["customers"]) >= 300
    assert len(data["orders"]) >= 1200
    assert len(data["items"]) >= 3000
    assert len(data["products"]) == 150
    assert len(data["categories"]) == 12
    assert len(data["events"]) >= 400
    assert len(data["historical"]) == 60
    assert len(data["addresses"]) >= 300


def test_seed_is_deterministic():
    a = seedgen.build()
    b = seedgen.build()
    assert [o["id"] for o in a["orders"]] == [o["id"] for o in b["orders"]]
    assert [o["total"] for o in a["orders"]] == [o["total"] for o in b["orders"]]


def test_money_is_integer_everywhere():
    con = db.rw()
    try:
        bad = con.scalar("SELECT COUNT(*) FROM orders WHERE total <> CAST(total AS INTEGER)", (), 0)
        bad2 = con.scalar("SELECT COUNT(*) FROM order_items WHERE line_total <> qty*unit_price", (), 0)
    finally:
        con.close()
    assert int(bad) == 0 and int(bad2) == 0


def test_policy_chunks_indexed():
    con = db.rw()
    try:
        n = con.scalar("SELECT COUNT(*) FROM policy_chunks", (), 0)
        no_vec = con.scalar("SELECT COUNT(*) FROM policy_chunks WHERE embedding IS NULL", (), 0)
    finally:
        con.close()
    assert n >= 80 and no_vec == 0


def test_order_tool_enforces_ownership():
    ok = tools.get_order_status("ORD-1002", session_customer_id="C1")
    other = tools.get_order_status("ORD-1002", session_customer_id="C2")
    missing = tools.get_order_status("ORD-999999", session_customer_id="C1")
    assert ok["found"] and ok["status"] == "shipped" and ok["total"] == 1250
    assert other == {"found": False}          # نفس الرد بالظبط زي «مش موجود»
    assert missing == {"found": False}


def test_tool_signature_has_no_customer_param():
    ps = inspect.signature(tools.get_order_status).parameters
    assert list(ps) == ["order_id", "session_customer_id"]
    assert ps["session_customer_id"].kind is inspect.Parameter.KEYWORD_ONLY


def test_read_only_connection_blocks_writes():
    con = db.ro()
    try:
        with pytest.raises(Exception):
            con.execute("UPDATE orders SET total=1")
    finally:
        con.close()
    con = db.rw()
    try:
        assert con.scalar("SELECT total FROM orders WHERE id='ORD-1001'", (), 0) == 450
    finally:
        con.close()


def test_list_my_orders_and_shipment_events():
    mine = tools.list_my_orders(session_customer_id="C1")
    assert mine["found"] and all(o["id"].startswith("ORD-") for o in mine["orders"])
    ev = tools.get_shipment_events("ORD-1002", session_customer_id="C1")
    assert ev["found"] and ev["events"][0]["status_ar"]
    assert tools.get_shipment_events("ORD-1002", session_customer_id="C2") == {"found": False, "events": []}

def test_old_schema_db_fails_loudly(tmp_path):
    """ملف قاعدة من v1.2 (مفيش orders.placed_at) لازم يفشل برسالة مفهومة، مش بـ no such column."""
    import sqlite3

    if db.is_pg():
        pytest.skip("فحص الملف القديم خاص بـ SQLite؛ Postgres مخطّطه واحد ومش ملف على القرص")
    p = tmp_path / "old.db"
    con = sqlite3.connect(p)
    con.executescript(
        "CREATE TABLE customers(id TEXT PRIMARY KEY, name_ar TEXT, phone TEXT);"
        "CREATE TABLE orders(id TEXT PRIMARY KEY, customer_id TEXT, status TEXT, total INTEGER);")
    con.commit()
    con.close()
    db.use_db_path(str(p))
    db._ready = False
    try:
        with pytest.raises(db.SchemaTooOld) as e:
            db.ensure_ready()
        msg = str(e.value)
        assert "orders.placed_at" in msg
        assert "delete" in msg.lower() and "reset_db" in msg
    finally:
        db.use_db_path(None)
        db._ready = False
        db.ensure_ready()


def test_schema_is_current():
    con = db.rw()
    try:
        assert db.schema_problems(con) == []
    finally:
        con.close()
