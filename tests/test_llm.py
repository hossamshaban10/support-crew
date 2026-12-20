"""طبقة الـ LLM: الأوضاع، الـ failover، والـ parsing — من غير أي شبكة حقيقية."""
import json

from app import config, llm, llm_stub


def test_offline_mode_returns_none(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    assert llm.mode() == "offline"
    assert llm.available() is False
    assert llm.complete("default", "s", "u") is None


def test_mock_mode_is_schema_valid(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "mock")
    assert llm.mode() == "mock"
    out = llm.complete("critic", "s", "u", want_json=True)
    assert json.loads(out)["grounded"] == 5
    text = llm.complete("default", "s", "u", ctx={"facts": {"kind": "order_status"}})
    assert "{order.id}" in text and not any(ch.isdigit() for ch in text)


def test_stub_mode_varies_wording(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "stub")
    llm_stub.reset()
    facts = {"kind": "order_status", "tone": "neutral",
             "order": {"id": "ORD-1", "status": "في الطريق", "eta": "1 يناير"}}
    texts = {llm.complete("default", "s", "u", ctx={"facts": facts}) for _ in range(5)}
    assert len(texts) > 1
    assert all("{order.id}" in t for t in texts)


def test_dead_gemini_model_is_skipped_and_failover_happens(monkeypatch):
    calls = []

    import httpx

    class Resp:
        def __init__(self, code, text="ok"):
            self.status_code, self._text = code, text

        def raise_for_status(self):
            if self.status_code >= 400:
                req = httpx.Request("POST", "https://example.invalid")
                raise httpx.HTTPStatusError("boom", request=req,
                                            response=httpx.Response(self.status_code, request=req))

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": self._text}]}}]}

    def fake_post(url, **kw):
        calls.append(url)
        if "dead-model" in url:
            return Resp(404)
        return Resp(200, "hello")

    monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(config, "GEMINI_MODEL", "dead-model")
    monkeypatch.setattr(config, "GEMINI_MODEL_FALLBACKS", ["live-model"])
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    llm.stats["dead_models"] = []
    assert llm.complete("default", "s", "u") == "hello"
    assert "dead-model" in llm.stats["dead_models"]
    assert any("live-model" in c for c in calls)


def test_groq_is_used_for_critic_first(monkeypatch):
    seen = {}

    class Resp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "critic-out"}}]}

    def fake_post(url, **kw):
        seen["url"] = url
        return Resp()

    monkeypatch.setattr(config, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "g")
    monkeypatch.setattr(config, "GROQ_API_KEY", "k")
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    assert llm.complete("critic", "s", "u") == "critic-out"
    assert "groq" in seen["url"]


def test_parse_json_tolerates_noise():
    assert llm.parse_json('```json\n{"a": 1}\n```')["a"] == 1
    assert llm.parse_json("not json") is None
    assert llm.parse_json("") is None
