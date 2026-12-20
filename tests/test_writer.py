"""الـ Writer: الـ placeholders إلزامية، والأرقام المكتوبة بإيد الموديل مرفوضة."""
import pytest

from app import agents, db, graph, llm, llm_stub, prompts
from app import facts as F


@pytest.fixture
def fake_llm(monkeypatch):
    """موديل مزيف: بيرجّع النص اللي نحدده، ويسجّل النداءات."""
    state = {"text": "", "calls": 0}

    def complete(role, system, user, want_json=False, ctx=None):
        state["calls"] += 1
        return state["text"]

    monkeypatch.setattr(llm, "available", lambda role="default": True)
    monkeypatch.setattr(llm, "complete", complete)
    return state


def test_model_text_with_typed_number_is_rejected(user_c1, fake_llm):
    fake_llm["text"] = "أوردر ORD-1002 هيوصل 10 ديسمبر."
    out = graph.handle_message(user_c1, "فين طلبي ORD-1002؟")
    assert out["fallback_used"] is True            # رجع للقالب الحتمي
    assert "10 ديسمبر" in out["reply"]             # المعلومة الصحيحة موجودة، من الحقائق


def test_model_text_with_placeholders_is_used(user_c1, fake_llm):
    # ORD-1002 اتأخر، فالحقائق بتطلب كمان {order.late_ar} و{order.escalation}
    fake_llm["text"] = ("أوردرك {order.id} دلوقتي {order.status}، وميعاده {order.eta}. "
                        "{order.late_ar} عن الميعاد، و{order.escalation}.")
    out = graph.handle_message(user_c1, "فين طلبي ORD-1002؟")
    assert out["fallback_used"] is False
    assert "أوردرك ORD-1002" in out["reply"] and "10 ديسمبر" in out["reply"]


def test_model_promise_is_rejected(user_c1, fake_llm):
    fake_llm["text"] = "أوردرك {order.id} {order.status} وميعاده {order.eta} وأضمنلك إنه هيوصل."
    out = graph.handle_message(user_c1, "فين طلبي ORD-1002؟")
    assert out["fallback_used"] is True
    assert "أضمنلك" not in out["reply"]


def test_model_missing_required_placeholder_is_rejected(user_c1, fake_llm):
    fake_llm["text"] = "أوردرك {order.id} في الطريق."     # من غير الميعاد
    out = graph.handle_message(user_c1, "فين طلبي ORD-1002؟")
    assert out["fallback_used"] is True


def test_model_unknown_placeholder_is_rejected(user_c1, fake_llm):
    fake_llm["text"] = "أوردرك {order.id} {order.missing} {order.status} {order.eta}"
    out = graph.handle_message(user_c1, "فين طلبي ORD-1002؟")
    assert out["fallback_used"] is True


def test_model_claim_that_money_moved_is_rejected(user_c1, fake_llm):
    fake_llm["text"] = "استلمنا طلبك على {order.id} وتم استرجاع الفلوس."
    out = graph.handle_message(user_c1, "عايز أرجّع الفلوس بتاعة ORD-1001")
    assert out["fallback_used"] is True
    assert "تم استرجاع" not in out["reply"]


def test_identity_answer_must_disclose_bot(user_c1, fake_llm):
    fake_llm["text"] = "أهلاً، أنا هنا لمساعدتك في أي وقت."
    out = graph.handle_message(user_c1, "إنت إنسان؟")
    assert out["fallback_used"] is True
    assert any(m in out["reply"] for m in ("بوت", "آلي"))


def test_stub_model_varies_wording_but_keeps_facts(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda role="default": True)
    monkeypatch.setattr(llm, "mode", lambda: "stub")
    llm_stub.reset()
    replies, facts = set(), set()
    for _ in range(6):
        db.reset_state()
        db.set_session("w-user", "C1")
        out = graph.handle_message("w-user", "فين طلبي ORD-1002؟")
        replies.add(out["reply"])
        facts.add(out["state"]["facts"]["order"]["eta"])
    assert len(replies) > 1 and facts == {"10 ديسمبر"}


def test_fill_raises_on_unknown_placeholder():
    with pytest.raises(F.FactError):
        F.fill("{order.nope}", {"order": {"id": "ORD-1"}})


def test_required_placeholders_depend_on_kind():
    facts = F.build("order_status", order={"id": "ORD-1", "status": "في الطريق", "eta": "1 يناير", "total": 10},
                    asked_total=True)
    assert F.required(facts) == {"{order.status}", "{order.eta}", "{order.total}"}
