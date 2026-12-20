"""واجهة FastAPI: شات العميل، لوحة المراجعة، الـ API، و webhook تيليجرام.

كل مسارات المراجعة محمية بمفتاح (X-Reviewer-Key) بمقارنة ثابتة الوقت.
لوحة المفاتيح دي حد أدنى للأمان — التوثيق الحقيقي (SSO) مكتوب في README كخطوة قبل النشر العام.
"""
import hmac
import json

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import analytics, approvals, bot, config, db, graph, llm
from .labels import API_ERRORS
from . import facts as F

app = FastAPI(title="support-crew", version="2.0")


# ---------------------------------------------------------------- النماذج
class ChatIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=2000)


class DecideIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = ""
    amount: int | None = None
    reviewer: str = "reviewer"


# ---------------------------------------------------------------- المصادقة
def _key_ok(provided: str) -> bool:
    return bool(provided) and hmac.compare_digest(str(provided), str(config.REVIEWER_KEY))


def require_key(x_reviewer_key: str = Header(default="")):
    if not _key_ok(x_reviewer_key):
        raise HTTPException(status_code=401, detail=API_ERRORS["reviewer_key"])
    return True


def require_cron(authorization: str = Header(default=""), x_reviewer_key: str = Header(default="")):
    token = (authorization or "").replace("Bearer ", "").strip()
    if config.CRON_SECRET:
        if not hmac.compare_digest(token, config.CRON_SECRET):
            raise HTTPException(status_code=401, detail=API_ERRORS["cron_secret"])
    elif not _key_ok(x_reviewer_key):
        raise HTTPException(status_code=401, detail=API_ERRORS["key"])
    return True


@app.on_event("startup")
def _startup():
    db.ensure_ready()


# ---------------------------------------------------------------- الصفحات
@app.get("/")
def chat_page():
    return FileResponse(config.ROOT / "static" / "chat.html")


@app.get("/review")
def review_page():
    return FileResponse(config.ROOT / "static" / "review.html")


# ---------------------------------------------------------------- الشات
@app.post("/chat")
def chat(inp: ChatIn):
    out = graph.handle_message(inp.user_id, inp.text)
    return {"reply": out["reply"], "conv_id": out["conv_id"], "kind": out.get("kind"),
            "fallback": out.get("fallback_used", False)}


@app.get("/outbox/{user_id}")
def outbox(user_id: str):
    """قرارات المشرف اللي لسه ما وصلتش للعميل — الويب بيسحبها كل شوية."""
    rows = approvals.drain_outbox(user_id)
    return {"messages": [{"id": r["id"], "text": r["text"], "kind": r.get("kind"),
                          "created_at": r.get("created_at")} for r in rows]}


@app.get("/api/conversations/{conv_id}")
def conversation(conv_id: str):
    """حالة محادثة: بتستخدمها كارت «قيد المراجعة» عشان يتحدث من غير ما الصفحة تتعمل لها reload."""
    con = db.rw()
    try:
        t = con.one("SELECT data, created_at FROM traces WHERE conv_id=?", (conv_id,))
        if t is None:
            raise HTTPException(status_code=404, detail=API_ERRORS["conv_missing"])
        data = json.loads(t["data"])
    finally:
        con.close()
    gate = next((s for s in data["spans"] if s["name"] == "approval_gate"), None)
    status = None
    if gate:
        con = db.rw()
        try:
            row = con.one("SELECT status FROM approvals WHERE id=?", (gate["approval_id"],))
        finally:
            con.close()
        status = row["status"] if row else None
    return {"conv_id": conv_id, "kind": (data["spans"][-1].get("kind") if data["spans"] else None),
            "approval": {"id": gate["approval_id"], "amount": gate.get("amount"), "status": status} if gate else None}


# ---------------------------------------------------------------- الصحة
@app.get("/api/health")
def health():
    db.ensure_ready()
    con = db.rw()
    try:
        counts = {t: con.scalar(f"SELECT COUNT(*) FROM {t}", default=0)
                  for t in ("customers", "orders", "order_items", "products", "policy_chunks", "conversation_turns")}
    finally:
        con.close()
    return {"status": "ok", "db": "postgres" if db.is_pg() else "sqlite",
            "persistent": db.is_pg(), "pgvector": db.has_pgvector(),
            "llm": llm.diagnostics(), "embedder": config.EMBEDDER,
            "counts": counts, "reviewer_key_set": config.REVIEWER_KEY != "change-me",
            "approval_secret_set": config.APPROVAL_SECRET != "change-me-too"}


# ---------------------------------------------------------------- المراجعة
@app.get("/api/approvals")
def api_approvals(status: str = "pending", _: bool = Depends(require_key)):
    return {"approvals": approvals.list_approvals(status)}


@app.post("/api/approvals/{approval_id}/decide")
def api_decide(approval_id: int, inp: DecideIn, _: bool = Depends(require_key)):
    try:
        return approvals.decide(approval_id, inp.decision, inp.reviewer, inp.reason, inp.amount)
    except approvals.ApprovalError as e:
        msg = str(e)
        if "مش موجود" in msg:
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=409, detail=msg)


@app.get("/api/queue")
def api_queue(_: bool = Depends(require_key)):
    return approvals.queue()


@app.get("/api/traces/{conv_id}")
def api_trace(conv_id: str, _: bool = Depends(require_key)):
    con = db.rw()
    try:
        row = con.one("SELECT data FROM traces WHERE conv_id=?", (conv_id,))
    finally:
        con.close()
    if row is None:
        raise HTTPException(status_code=404, detail=API_ERRORS["trace_missing"])
    return json.loads(row["data"])


@app.get("/api/analytics")
def api_analytics(_: bool = Depends(require_key)):
    return analytics.compute()


@app.get("/api/escalations")
def api_escalations(_: bool = Depends(require_key)):
    con = db.rw()
    try:
        rows = con.all("SELECT id,conv_id,user_id,reason,summary,status,created_at FROM escalations ORDER BY id DESC LIMIT 100")
    finally:
        con.close()
    return {"escalations": rows}


@app.post("/api/sweep")
def api_sweep(_: bool = Depends(require_cron)):
    return {"nudged": approvals.sweep()}


@app.get("/api/sweep")
def api_sweep_get(_: bool = Depends(require_cron)):
    return {"nudged": approvals.sweep()}


# ---------------------------------------------------------------- تيليجرام
@app.post("/telegram/{secret}")
async def telegram_webhook(secret: str, request: Request):
    if not config.TELEGRAM_WEBHOOK_SECRET or not hmac.compare_digest(secret, config.TELEGRAM_WEBHOOK_SECRET):
        raise HTTPException(status_code=401, detail=API_ERRORS["tg_secret"])
    try:
        update = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail=API_ERRORS["tg_json"])
    return bot.handle_update(update)


@app.post("/api/telegram/set-webhook")
def set_webhook(_: bool = Depends(require_key)):
    ok, detail = bot.set_webhook(config.PUBLIC_BASE_URL)
    if not ok:
        raise HTTPException(status_code=409, detail=detail)
    return {"ok": True, "detail": detail}
