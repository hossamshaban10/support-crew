"""أدوات الوكلاء. كلها للقراءة فقط، وفحص الملكية جوه الأداة نفسها.

القاعدة اللي مش بتتكسر: الـ customer_id بييجي من الجلسة (كود) ومش بارامتر بيشوفه الموديل.
لو رقم الأوردر مش موجود أو موجود لعميل تاني، الرد واحد بالظبط (مفيش تسريب وجود).
"""
import re
from datetime import date

from . import config, db

from .labels import ORDER_STATUS_AR as STATUS_AR, SHIPMENT_EVENT_AR as EVENT_STATUS_AR, \
    ESCALATION_OFFER, late_ar
_MONTHS = ["يناير", "فبراير", "مارس", "إبريل", "مايو", "يونيو", "يوليو", "أغسطس",
           "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
ORDER_ID_RX = re.compile(r"\bORD-\d{3,6}\b", re.IGNORECASE)


def date_ar(iso) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(str(iso)[:10])
    return f"{d.day} {_MONTHS[d.month - 1]}"


# الحالات اللي ممكن تكون متأخرة. المسلّم والملغي مش بيتأخروا أبداً.
OPEN_STATUSES = ("shipped", "processing", "delayed")


def late_fields(status: str, event_date) -> dict:
    """هل الميعاد المتوقع عدّى والاوردر لسه مش مسلّم؟ (المقارنة بتوقيت المشروع، مش توقيت السيرفر)."""
    empty = {"late": False, "days_late": 0, "late_ar": "", "escalation_ar": ""}
    if status not in OPEN_STATUSES or not event_date:
        return empty
    try:
        expected = date.fromisoformat(str(event_date)[:10])
    except ValueError:
        return empty
    days = (config.today() - expected).days
    if days <= 0:
        return empty
    return {"late": True, "days_late": days, "late_ar": late_ar(days), "escalation_ar": ESCALATION_OFFER}


def get_order_status(order_id: str, *, session_customer_id: str) -> dict:
    """حالة أوردر واحد. فحص الملكية جوه الأداة (order_id + customer_id من الجلسة)."""
    if not session_customer_id or not ORDER_ID_RX.fullmatch(order_id or ""):
        return {"found": False}
    con = db.ro()
    try:
        row = con.one("SELECT id,status,event_date,total,placed_at,payment_method FROM orders "
                      "WHERE id=? AND customer_id=?", (order_id.upper(), session_customer_id))
        if row is None:
            return {"found": False}
        items = con.all("SELECT oi.qty, p.name_ar FROM order_items oi JOIN products p ON p.id=oi.product_id "
                        "WHERE oi.order_id=? ORDER BY oi.id", (row["id"],))
    finally:
        con.close()
    return {
        "found": True, "id": row["id"], "status": row["status"],
        "status_ar": STATUS_AR[row["status"]], "eta_iso": row["event_date"],
        "eta_ar": date_ar(row["event_date"]), "placed_ar": date_ar(row["placed_at"]),
        "total": row["total"], "payment_method": row["payment_method"],
        "items": [f"{i['name_ar']} × {i['qty']}" for i in items],
        **late_fields(row["status"], row["event_date"]),
    }


def list_my_orders(*, session_customer_id: str, limit: int = 5) -> dict:
    """آخر أوردرات العميل. نفس الفحص: مفيش customer_id من بره."""
    if not session_customer_id:
        return {"found": False, "orders": []}
    con = db.ro()
    try:
        rows = con.all("SELECT id,status,event_date,total,placed_at FROM orders WHERE customer_id=? "
                       "ORDER BY placed_at DESC LIMIT ?", (session_customer_id, int(limit)))
    finally:
        con.close()
    return {"found": bool(rows),
            "orders": [{"id": r["id"], "status": r["status"], "status_ar": STATUS_AR[r["status"]],
                        "eta_ar": date_ar(r["event_date"]), "total": r["total"],
                        "placed_ar": date_ar(r["placed_at"]),
                        **late_fields(r["status"], r["event_date"])} for r in rows]}


def get_shipment_events(order_id: str, *, session_customer_id: str) -> dict:
    """أحداث الشحنة بتاعة أوردر (بعد فحص الملكية)."""
    if not session_customer_id or not ORDER_ID_RX.fullmatch(order_id or ""):
        return {"found": False, "events": []}
    con = db.ro()
    try:
        ok = con.one("SELECT id FROM orders WHERE id=? AND customer_id=?", (order_id.upper(), session_customer_id))
        if ok is None:
            return {"found": False, "events": []}
        rows = con.all("SELECT e.ts,e.status,e.location FROM shipment_events e "
                       "JOIN shipments s ON s.id=e.shipment_id WHERE s.order_id=? ORDER BY e.ts", (order_id.upper(),))
    finally:
        con.close()
    return {"found": bool(rows),
            "events": [{"ts_ar": date_ar(r["ts"]), "status_ar": EVENT_STATUS_AR.get(r["status"], r["status"]),
                        "location": r["location"]} for r in rows]}
