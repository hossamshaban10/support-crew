"""واجهة الـ API: الحماية، الحالات، والـ endpoints."""
import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.api import app

KEY = {"X-Reviewer-Key": config.REVIEWER_KEY}


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_health_reports_db_and_llm(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["db"] in ("sqlite", "postgres")
    assert body["counts"]["orders"] >= 1200 and body["llm"]["mode"] in ("offline", "live", "mock", "stub")


def test_chat_returns_reply_and_kind(client):
    db.set_session("api-user", "C1")
    r = client.post("/chat", json={"user_id": "api-user", "text": "فين طلبي ORD-1002؟"})
    body = r.json()
    assert r.status_code == 200 and "ORD-1002" in body["reply"] and body["kind"] == "order_status"


def test_chat_validates_input(client):
    assert client.post("/chat", json={"user_id": "u", "text": ""}).status_code == 422
    assert client.post("/chat", json={"user_id": "", "text": "x"}).status_code == 422


def test_reviewer_endpoints_require_key(client):
    assert client.get("/api/approvals").status_code == 401
    assert client.get("/api/queue").status_code == 401
    assert client.get("/api/analytics").status_code == 401
    assert client.get("/api/approvals", headers={"X-Reviewer-Key": "wrong"}).status_code == 401


def test_approval_flow_over_http(client):
    db.set_session("api-user", "C1")
    client.post("/chat", json={"user_id": "api-user", "text": "عايز أرجّع الفلوس بتاعة ORD-1001"})
    pending = client.get("/api/approvals", headers=KEY).json()["approvals"]
    aid = pending[0]["id"]
    r = client.post(f"/api/approvals/{aid}/decide", json={"decision": "approve", "reason": "ok"}, headers=KEY)
    assert r.status_code == 200 and r.json()["status"] == "executed"
    assert client.post(f"/api/approvals/{aid}/decide", json={"decision": "approve"}, headers=KEY).status_code == 409
    assert client.post("/api/approvals/999999/decide", json={"decision": "approve"}, headers=KEY).status_code == 404
    assert client.post(f"/api/approvals/{aid}/decide", json={"decision": "maybe"}, headers=KEY).status_code == 422
    out = client.get("/outbox/api-user").json()["messages"]
    assert out and out[0]["kind"] == "decision"


def test_trace_and_conversation_endpoints(client):
    db.set_session("api-user", "C1")
    conv = client.post("/chat", json={"user_id": "api-user", "text": "فين طلبي ORD-1002؟"}).json()["conv_id"]
    assert client.get(f"/api/traces/{conv}").status_code == 401
    data = client.get(f"/api/traces/{conv}", headers=KEY).json()
    assert any(s["name"] == "contract_net" for s in data["spans"])
    assert client.get("/api/conversations/does-not-exist").status_code == 404


def test_sweep_requires_cron_secret(client):
    assert client.post("/api/sweep").status_code == 401
    assert client.post("/api/sweep", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.post("/api/sweep", headers={"Authorization": f"Bearer {config.CRON_SECRET}"}).status_code == 200


def test_telegram_webhook_checks_secret(client):
    assert client.post("/telegram/wrong-secret", json={}).status_code == 401


def test_pages_are_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/review").status_code == 200
