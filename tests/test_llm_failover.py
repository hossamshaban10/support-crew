"""فشل الموديل مبيبقاش صامت: موديل اتشال من المزوّد (404) بيتشال من القائمة،
   اللي بعده بيتجرّب، والخطأ بيتسجل في diagnostics ويظهر في /api/health."""
import httpx

from app import config, llm


def _resp(code, text="حسناً"):
    req = httpx.Request("POST", "https://example.invalid")
    if code == 200:
        return httpx.Response(200, request=req, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})
    return httpx.Response(code, request=req, json={"error": {"code": code}})


def _setup(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "model-old")
    monkeypatch.setattr(config, "GEMINI_MODEL_FALLBACKS", ["model-new", "model-latest"])
    llm.stats.update({"calls": 0, "failures": 0, "last_error": None, "provider": None,
                      "gemini_model": None, "dead_models": []})


def test_retired_model_falls_through_to_next(monkeypatch):
    _setup(monkeypatch)
    tried = []

    def fake_post(url, **kw):
        model = url.split("/models/")[1].split(":")[0]
        tried.append(model)
        return _resp(404) if model == "model-old" else _resp(200, f"رد من {model}")

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    assert llm.complete("default", "sys", "usr") == "رد من model-new"
    assert tried[:2] == ["model-old", "model-new"]
    assert llm.stats["gemini_model"] == "model-new"
    assert "model-old" in llm.stats["dead_models"]


def test_dead_model_is_not_retried(monkeypatch):
    _setup(monkeypatch)
    tried = []

    def fake_post(url, **kw):
        model = url.split("/models/")[1].split(":")[0]
        tried.append(model)
        return _resp(404) if model == "model-old" else _resp(200)

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    llm.complete("default", "sys", "usr")
    llm.complete("default", "sys", "usr")
    assert tried.count("model-old") == 1


def test_all_models_dead_returns_none_but_reports(monkeypatch):
    _setup(monkeypatch)
    monkeypatch.setattr(llm.httpx, "post", lambda url, **kw: _resp(404))
    assert llm.complete("default", "sys", "usr") is None
    diag = llm.diagnostics()
    assert diag["last_error"] and "404" in diag["last_error"]
    assert set(diag["dead_models"]) == {"model-old", "model-new", "model-latest"}


def test_transient_error_tries_next_model(monkeypatch):
    _setup(monkeypatch)
    tried = []

    def fake_post(url, **kw):
        model = url.split("/models/")[1].split(":")[0]
        tried.append(model)
        return _resp(503) if model == "model-old" else _resp(200)

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    assert llm.complete("default", "sys", "usr")
    assert "model-old" not in llm.stats["dead_models"]   # 503 مؤقت: مش ميت
