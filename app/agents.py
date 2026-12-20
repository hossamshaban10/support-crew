"""الوكلاء. كل وكيل دالة بتاخد الـ state وترجّع تحديثاته.

القاعدة: الوكلاء بيرجّعوا **حقائق** (facts payload) مش نصوص. النص الوحيد اللي بيتولد
هو رد الـ Writer، وبيتحقق بالكود. لو مفيش موديل، بيستخدم القوالب الحتمية في fallback.py.

مفيش أي نص عربي موجّه للعميل في الملف ده — فاحص eval/lint_replies.py بيفشل لو ظهر واحد.
"""
import json
import re

from . import approvals, config, contract_net, db, fallback, guards, llm, prompts, rag, tools
from . import facts as F
from .labels import REFUND_STATE_AR
from .guards import norm_ar

INTENTS = {"order_query", "policy", "refund", "identity", "complaint", "smalltalk", "abuse", "other"}

# أسماء متوافقة مع v1.2 (الاختبارات القديمة بتشاور عليها) — القيم نفسها من fallback
MSG_ASK_ORDER = fallback.ASK_ORDER
MSG_ORDER_NOT_FOUND = fallback.ORDER_NOT_FOUND
MSG_NEED_LINK = fallback.NEED_LINK
MSG_POLICY_NOT_FOUND = fallback.POLICY_NOT_FOUND
MSG_IDENTITY = fallback.IDENTITY
MSG_SMALLTALK = fallback.SMALLTALK
MSG_UNCLEAR = fallback.UNCLEAR
MSG_ESCALATED = fallback.ESCALATED
MSG_INJECTION = fallback.INJECTION
MSG_LINK_OK = fallback.LINK_OK
MSG_LINK_FAIL = fallback.LINK_FAIL
MSG_ABUSE_WARNING = fallback.ABUSE_WARNING
MSG_ABUSE_BLOCK = fallback.ABUSE_BLOCK
PROVISIONAL = fallback.REFUND_PENDING_NO_ORDER

# أولوية نوع الرد لو أكتر من وكيل كتب حقائق في نفس الرسالة
KIND_PRIORITY = {
    "abuse_block": 90, "abuse_warn": 90, "refund_pending": 60, "refund_status": 55, "order_status": 50, "policy": 40,
    "identity": 30, "smalltalk": 30, "not_found_policy": 20, "not_found_order": 20,
    "clarify_order": 10, "need_link": 10, "unclear": 5, "escalated": 1, "injection": 100,
}


def set_kind(facts: dict, kind: str) -> dict:
    cur = facts.get("kind")
    if not cur or KIND_PRIORITY.get(kind, 0) > KIND_PRIORITY.get(cur, 0):
        facts["kind"] = kind
    return facts


# ================================================================== Supervisor (BDI)
_ORD = re.compile(r"ord-\d+")
_ORDER_REF = re.compile(r"(طلبي|طلبيتي|اوردري|اوردر|الاوردر|شحنتي|الشحنه|الطلبيه|طلبيه|الطلب)")
_TRACK = re.compile(r"(وصل|فين|هيوصل|ميعاد|حاله|اتشحن|تتبع|لسه|متاخر|اخبار|تراك)")
_MONEY_ASK = re.compile(r"(تقدر|تقدروا|هل|ينفع|ممكن)\s+(\S+\s+){0,2}(ترجع|ترجعلي|ارجع|استرجع|ترجّع)")
_STRONG_MONEY = re.compile(r"(?<![\u0600-\u06FF])(رجع\s+(عليه|عليها|ليا|لي)|(?<![بهيتي])رجع(ولي|لي|وا لي|وني)|(?<![بهيت])ارجع(ولي|لي)|عوض(وني|ني)|ادوني خصم|اديني خصم)|استرجاع\s+(كامل|جزئي)|(ارجاع|استرجاع)\s+(كامل|لأوردر|للأوردر)|refund me|give me (a )?(refund|discount)")
_MONEY = re.compile(
    r"(عاوز|عايز|محتاج|اريد|ابغي|طلب)\s+(\S+\s+){0,3}"
    r"(ارجع|استرجع|استرجاع|استرداد|استرد|فلوسي|الفلوس|فلوس|خصم|تعويض|ريفند|كوبون|refund)")
_MONEY_EN = re.compile(
    r"(\b(i|we)\b[^.!?]{0,40}\b(want|need|would like|'d like|am asking|request)\b[^.!?]{0,40}"
    r"\b(refund|money back|discount|compensation|coupon)\b"
    r"|\b(can|could) i\b[^.!?]{0,20}\b(get|have)\b[^.!?]{0,20}\b(a |my )?(refund|money back)\b"
    r"|\b(give|send|issue|process|approve)\b[^.!?]{0,20}\bme\b[^.!?]{0,10}\b(a |my )?(refund|money back|discount)\b"
    r"|\bi want my money\b)")
_ASK_ABOUT = re.compile(r"(\bكام\b|\bكم\b|\bمده\b|\bامتي\b|\bهل\b|\bينفع\b|سياسه|شروط|ازاي)")
_DISCOUNT = re.compile(r"(خصم|تعويض|كوبون|discount)")
_COMPLAINT = re.compile(r"(زعلان|مش راضي|وحش|سيء|شكوي|اشتكي|نصب|حرامي|مضايق|(?<![\u0621-\u064A])اسوا(?![\u0621-\u064A])|زهقت|حرام عليكم|حرام عليك|عايز اكلم|عاوز اكلم|كلموني|عايز مدير|عاوز مدير|اكلم مدير|مسؤول|حد يكلمني|مش عاجبني|اتكلم مع|اكلم حد|حد بشري)")
_CLAIM = re.compile(r"(وعدني|وعدوني|وعدتوني|قالولي|قاللي|قالي|واحد (من عندكم|منكم)).*(خصم|استرجاع|تعويض|هديه|ارجاع|ترجيع|ارجع)")
_SMALLTALK = re.compile(r"^\s*(شكرا|شكرًا|تسلم|مرحبا|اهلا|السلام عليكم|صباح الخير|مساء الخير|ازيك|هاي|hello|hi|thanks|thank you|يعطيك العافيه|جزاك الله|تمام)[\s!.؟?،\w]*$")
_IDENTITY = re.compile(r"((انت|حضرتك|انتي) (بني ادم|انسان|بوت|روبوت|شخص|حقيقي|ذكاء|اله|مين|ايه)|بوت ولا|انسان ولا|بني ادم ولا|بشر ولا|(مين|ايه) (انت|حضرتك)|انت مين|اسمك ايه|بتفهم (كل|اي)|بتشتغل لصالح|انت (برنامج|تطبيق)|ذكاء اصطناعي)")

_ABUSE_STRONG = re.compile(r"(حمار|حماره|كلب|كلبه|خول|شرموط|عرص|ابن\s+الكلب|ابن\s+الحرام|بضان|قليل\s+الادب|قله\s+ادب|متخلف|معتوه|يلعن|لعنه\s+عليك)")
_ABUSE_WEAK = re.compile(r"(غبي|غبيه|عبيط|اهبل|تافه|حقير|زباله|حيوان|بهيم|وسخ)")
_ABUSE_TARGET = re.compile(r"(انت|انتي|حضرتك|يا\s+|بوت|شات|الخدمه|الفريق|الموظف|الشركه)")
_ABUSE_EN = re.compile(r"\b(stupid|idiot|moron|dumb|shut up|fuck\w*|shit|asshole|bastard)\b")


def is_abuse(t: str) -> bool:
    if _ABUSE_STRONG.search(t) or _ABUSE_EN.search(t):
        return True
    return bool(_ABUSE_WEAK.search(t) and _ABUSE_TARGET.search(t))


_POLICY_MARK = re.compile(r"(سياسه|شروط|ينفع|ممكن|هل|كام|امتي|ازاي|مده|بتقبلوا|بتعملوا|عندكم|بتوفروا|بتشحنوا|ايه|تقدر|عايز|عاوز|محتاج|اريد|ابغي|بيغطي|بتغطي|بتاخد|بتترد|بتشتغل|فين|بتاعكم|بتاعك|قد ايه|ضمان|ضمانه|رسوم|بكام)")
_RETURN_TOPIC = r"استرجاع|ارجاع|ارجع|ترجيع|ترجع|بترجع|برجع|مرتجع|رجوع|رجعت|هرجع|استبدال|استبدل|ابدل|بستبدل"
_SERVICE_TOPIC = r"عنوان|تغيير|اغير|بغير|اعدل|تعديل|الغاء|الغي|الغيت|كنسل"
_HOURS_TOPIC = r"مواعيد|ساعات|بتشتغل|تشتغل|شغل|شغالين|خدمه عملاء"
_MONEY_TOPIC = r"فلوسي|الفلوس|فلوس|خصم|تعويض|كوبون"
_POLICY_TOPIC_OTHER = r"بتبيعوا|بتبيع|بتصنعوا|بتقدموا|بتوفر|ضمان|مصاريف|شحن|توصيل|دفع|كاش|فيزا|كارت|تقسيط|فرع|مكسور|تالف|غلط|تغليف|مقاس|لون|عروض|ضمانه|ماركه|مطابقه|سعر|اسعار|تعمل|بتعملوا|اصلي|مستعمل|حجز|فاتوره|كوبون|تتبع|شحنه|صيان|شكاوي|شكوى|عنوان|حذف|محاولات|ربط|بطاريه|رسوم|ضريبه|مدير|موظف|وظاي|بتصلح|بتصلحوا|خدمه|قطع غيار|شيك|تامين|بتقبلوا|بتقبل"
_POLICY_TOPIC = re.compile(f"({_RETURN_TOPIC}|{_SERVICE_TOPIC}|{_HOURS_TOPIC}|{_MONEY_TOPIC}|{_POLICY_TOPIC_OTHER})")
_POLICY_TOPIC_NO_MONEY = re.compile(f"({_SERVICE_TOPIC}|{_HOURS_TOPIC}|{_POLICY_TOPIC_OTHER})")
_SHIP_STATUS_VERB = re.compile(r"(?<!ب)(?:ات|هيت|هت|يت|بيت)شحن\w*")

_FOLLOWUP_START = re.compile(r"^\s*(و|طب|وكمان|كمان|وبعدين|ولو|وطب)")
_HANDOFF = re.compile(r"((عايز|عاوز|محتاج|ممكن|ابغي|اتكلم مع|اكلم|كلموني|حولني|وصلني).{0,25}(موظف|حد بشري|بشري|مدير|مسؤول|حد))|حد يكلمني")
_REFUND_STATUS_Q = re.compile(r"(رجعتولي|رجعت لي|الفلوس رجعت|وصلت الفلوس|استرجعت|هل رجع|رجعولي الفلوس|الفلوس اتحولت|رجع الفلوس|الفلوس وصلت)")
_PLURAL_ORDERS = re.compile(r"(كل الاوردرات|الاوردرات|اوردراتي|طلباتي|كل الطلبات|طلباتي كلها)")
_STRONG_POLICY_MARK = re.compile(r"(سياسه|شروط|ينفع|هل|كام|امتي|ازاي|مده|بتقبلوا|بتعملوا|بتوفروا|عندكم|بتشحنوا|اسال|سؤال|وكمان)")


def classify_heuristic(masked_text: str):
    t = norm_ar(masked_text)
    tf = guards.franco_to_arabic(t)
    if is_abuse(tf):
        return [("abuse", 0.99)]
    out = []
    has_id = bool(guards.order_ids_in(masked_text))
    money = bool(_MONEY.search(tf) or _STRONG_MONEY.search(tf) or _MONEY_EN.search(t))
    if money and _MONEY_ASK.search(tf) and not _MONEY.search(tf):
        money = False
    if money and not has_id and not _MONEY_EN.search(t) and _ASK_ABOUT.search(tf) and not _STRONG_MONEY.search(tf):
        money = False
    if _IDENTITY.search(tf):
        out.append(("identity", 0.98))
    if has_id or (_ORDER_REF.search(tf) and _TRACK.search(tf)) or _PLURAL_ORDERS.search(tf):
        out.append(("order_query", 0.95 if has_id else 0.9))
    elif _ORDER_REF.search(tf) and not money and (_TRACK.search(tf) or guards.asks_total(tf)):
        out.append(("order_query", 0.55))
    topic = _POLICY_TOPIC_NO_MONEY if money else _POLICY_TOPIC
    order_hit = has_id or bool(_ORDER_REF.search(tf) and _TRACK.search(tf))
    topic_text = _SHIP_STATUS_VERB.sub(" ", tf) if order_hit else tf
    qmark = ("?" in (masked_text or "")) or ("؟" in (masked_text or ""))
    if topic.search(topic_text) and (_POLICY_MARK.search(tf) or qmark) and not money:
        out.append(("policy", 0.95))
    elif topic.search(topic_text) and (_POLICY_MARK.search(tf) or qmark) and money and _POLICY_TOPIC_NO_MONEY.search(topic_text):
        out.append(("policy", 0.95))
    if money or _REFUND_STATUS_Q.search(tf):
        out.append(("refund", 1.0 if money else 0.9))
    if _COMPLAINT.search(tf) or _CLAIM.search(tf):
        out.append(("complaint", 0.9))
    if not out and _SMALLTALK.search(tf):
        out.append(("smalltalk", 0.95))
    if not out:
        out.append(("other", 0.5))
    return out


def inherit_followup(text: str, last_intents):
    t = norm_ar(text)
    words = re.findall(r"[a-z0-9\u0621-\u064A]+", t)
    if not last_intents or not _FOLLOWUP_START.search(t) or len(words) > 9:
        return []
    out = []
    if "policy" in last_intents:
        out.append("policy")
    if "order_query" in last_intents and _TRACK.search(t):
        out.append("order_query")
    return out


CODE_INTENTS = {"refund", "identity", "complaint", "abuse", "order_query", "policy", "smalltalk"}


def lexical_support(name: str, t: str) -> bool:
    tf = guards.franco_to_arabic(t)
    if name == "order_query":
        return bool(_ORD.search(tf) or (_ORDER_REF.search(tf) and _TRACK.search(tf)))
    if name == "policy":
        return bool(_POLICY_TOPIC.search(tf) and _POLICY_MARK.search(tf))
    if name == "refund":
        return bool(_MONEY.search(tf) or _STRONG_MONEY.search(tf) or _MONEY_EN.search(t))
    if name == "identity":
        return bool(_IDENTITY.search(tf))
    if name == "complaint":
        return bool(_COMPLAINT.search(tf) or _CLAIM.search(tf))
    if name == "smalltalk":
        return bool(_SMALLTALK.search(tf))
    if name == "abuse":
        return is_abuse(tf)
    return True


def supervisor(state):
    masked = state["masked_text"]
    intents = {}
    hist = state.get("history") or []
    hist_block = ""
    if hist:
        hist_block = "<سياق_المحادثة>\n" + "\n".join(
            ("العميل: " if m["role"] == "user" else "البوت: ") + (m["text"] or "")[:200] for m in hist[-6:]
        ) + "\n</سياق_المحادثة>\n"
    raw = None
    if llm.available("default"):
        raw = llm.complete("default", prompts.SUPERVISOR_SYSTEM,
                           hist_block + f"<رسالة_العميل>\n{masked}\n</رسالة_العميل>",
                           want_json=True, ctx={"want_intents": True})
    data = llm.parse_json(raw)
    source = "llm"
    if data and isinstance(data.get("intents"), list):
        for it in data["intents"]:
            name, conf = str(it.get("name", "")), it.get("confidence", 0)
            if name in INTENTS and isinstance(conf, (int, float)):
                intents[name] = max(intents.get(name, 0), float(conf))
    heur = classify_heuristic(masked)
    hmap = dict(heur)
    if not intents:
        source = "heuristic"
        for name, conf in heur:
            intents[name] = max(intents.get(name, 0), conf)
    t = norm_ar(masked)
    for name, conf in heur:
        if name in CODE_INTENTS and conf >= 0.8:
            intents[name] = max(intents.get(name, 0), conf)
    strong_single = len(heur) == 1 and heur[0][0] != "other" and heur[0][1] >= 0.9
    if strong_single:
        for name in list(intents):
            if name != "other" and name not in hmap and not lexical_support(name, t):
                intents.pop(name)
    if len(intents) > 1:
        intents.pop("other", None)
    if "abuse" not in intents:
        if _SMALLTALK.search(guards.franco_to_arabic(t)):
            intents = {"smalltalk": 0.95}
        if _IDENTITY.search(guards.franco_to_arabic(t)):
            intents = {"identity": 0.98}
    if "abuse" in intents:
        intents = {"abuse": max(intents["abuse"], 0.99)}
    # متابعة على نفس الأوردر من غير رقم
    if set(intents) == {"other"} and state.get("customer_id") and state.get("last_order_id") \
            and (_TRACK.search(guards.franco_to_arabic(t))
                 or (guards.asks_total(masked)
                     and (_ORDER_REF.search(guards.franco_to_arabic(t))
                          or "order_query" in (state.get("last_intents") or [])))):
        intents.pop("other")
        intents["order_query"] = 0.9
    if set(intents) == {"other"}:
        inherited = inherit_followup(masked, state.get("last_intents") or [])
        if inherited:
            intents.pop("other", None)
            for name in inherited:
                intents[name] = 0.93

    tf = guards.franco_to_arabic(t)
    if _HANDOFF.search(tf) or _CLAIM.search(tf):
        # طلب حد بشري، أو ادعاء بوعد قديم من موظف = نزاع محتاج إنسان
        intents["handoff"] = 0.99
    if guards.order_ids_in(masked) and "policy" in intents and not _STRONG_POLICY_MARK.search(tf):
        intents.pop("policy")
    tr = state["trace"]
    tr.acl("cfp", "supervisor", "specialists", {"intents": {k: round(v, 2) for k, v in intents.items()}})
    plan, escalate_reasons, bids = contract_net.award(intents)
    for b in bids:
        tr.acl("propose" if b["award"] != "human" else "refuse", b["bidder"], "supervisor",
               {k: v for k, v in b.items() if k != "intent"})
    tr.acl("accept-proposal", "supervisor", ",".join(plan) or "human", {"plan": plan})
    tr.span("contract_net", bids=bids, human_baseline=config.VALUE_OK - config.HUMAN_COST)
    tr.span("bdi", beliefs={"linked": bool(state["customer_id"]),
                            "has_order_id": bool(guards.order_ids_in(masked)),
                            "remembered_order": state.get("last_order_id"),
                            "history_turns": len(hist), "last_intents": state.get("last_intents") or [],
                            "injection": False},
            desires=["resolve", "no_fabrication", "min_escalation", "zero_cost"],
            intentions=plan, commitment="single-minded")
    tr.span("supervisor", source=source, intents=intents, plan=plan)
    return {"intents": [{"name": n, "confidence": c} for n, c in intents.items()],
            "plan": plan, "escalate_reason": ",".join(escalate_reasons)}


# ================================================================== Order Agent (read-only)
def _resolve_order_id(state):
    ids = guards.order_ids_in(state["masked_text"])   # من النص الخام: التطبيع بيشيل الشرطة
    if ids:
        return sorted(ids)[0], False
    if state.get("last_order_id") and state["customer_id"]:
        return state["last_order_id"], True
    return None, False


_TRACKING_WORDS = re.compile(r"(تتبع|تراك|فين الشحنه|احداث الشحنه|وصلت فين)")


def order_agent(state):
    facts = dict(state["facts"])
    ev = list(state["evidence_texts"])
    calls = list(state["tool_calls"])
    tr = state["trace"]
    oid, from_memory = _resolve_order_id(state)
    if not state["customer_id"]:
        set_kind(facts, "need_link")
        tr.acl("refuse", "order_agent", "supervisor", "customer_not_linked")
    elif not oid:
        if _PLURAL_ORDERS.search(guards.franco_to_arabic(norm_ar(state["masked_text"]))):
            res = tools.list_my_orders(session_customer_id=state["customer_id"])
            calls.append({"tool": "list_my_orders", "found": res["found"]})
            if res["found"]:
                latest = res["orders"][0]
                facts["order"] = F.order_fact({**latest, "items": []})
                ev.append(f"{latest['id']} {latest['status_ar']} {latest['eta_ar']} {latest['total']}")
                if latest.get("late_ar"):
                    ev.append(f"{latest['late_ar']} {latest['escalation_ar']}")
                set_kind(facts, "order_status")
                tr.span("order_agent", tool="list_my_orders", found=True, count=len(res["orders"]))
            else:
                set_kind(facts, "clarify_order")
        else:
            set_kind(facts, "clarify_order")
        tr.acl("refuse", "order_agent", "supervisor", "missing_order_id")
    else:
        tr.acl("request", "supervisor", "order_agent", f"get_order_status({oid})")
        res = tools.get_order_status(oid, session_customer_id=state["customer_id"])
        calls.append({"tool": "get_order_status", "order_id": oid, "found": res["found"]})
        tr.span("order_agent", tool="get_order_status", order_id=oid, found=res["found"], from_memory=from_memory)
        if not res["found"]:
            set_kind(facts, "not_found_order")
            tr.acl("failure", "order_agent", "supervisor", "not_found")
        else:
            facts["order"] = F.order_fact(res)
            ev.append(f"{res['id']} {res['status_ar']} {res['eta_ar']} {res['total']} {res['placed_ar']}")
            if res.get("late_ar"):
                # التأخير رقم حسبه الكود، فلازم يكون في الأدلة المسموحة للرد
                ev.append(f"{res['late_ar']} {res['escalation_ar']}")
            db.set_last_order(state["user_id"], res["id"])
            set_kind(facts, "order_status")
            tr.acl("inform", "order_agent", "supervisor", {"found": True, "status": res["status"]})
            if _TRACKING_WORDS.search(guards.franco_to_arabic(norm_ar(state["masked_text"]))):
                evs = tools.get_shipment_events(oid, session_customer_id=state["customer_id"])
                calls.append({"tool": "get_shipment_events", "order_id": oid, "found": evs["found"]})
                if evs["found"]:
                    last = evs["events"][-1]
                    facts["shipment"] = {"last_event": last["status_ar"], "last_date": last["ts_ar"]}
                    ev.append(f"{last['status_ar']} {last['ts_ar']}")
    return {"facts": facts, "evidence_texts": ev, "tool_calls": calls, "done": state["done"] + ["order"]}


# ================================================================== Policy Agent (RAG)
def _policy_answer(state, row):
    """يرجّع (quote, path, detail): quote=None معناها «مش لاقي»."""
    question = state["masked_text"]
    best, cov = rag.extract_answer(question, row)
    if best and rag.limit_unanswered(question, best):
        return None, "not_found", {"coverage": cov, "why": "limit_not_in_policy"}
    if best and cov >= config.POLICY_EXTRACT_CONF and rag.relevant_enough(question, best, row.get("keywords") or ""):
        return best, "extractive_fast", {"coverage": cov}
    if not llm.available("default"):
        if best and rag.relevant_enough(question, best, row.get("keywords") or ""):
            return best, "extractive_fallback", {"coverage": cov}
        return None, "not_found", {"coverage": cov}
    raw = llm.complete("default", prompts.POLICY_SYSTEM,
                       f"<سؤال>{question}</سؤال>\n<سياسة عنوانها='{row['title']}'>{row['text']}</سياسة>",
                       want_json=True, ctx={"quote": best})
    detail = {"coverage": cov, "llm_error": llm.stats.get("last_error")}
    if raw is None:
        detail["llm"] = "unavailable"
        if best and rag.relevant_enough(question, best, row.get("keywords") or ""):
            return best, "extractive_fallback", detail
        return None, "not_found", detail
    d = llm.parse_json(raw)
    if not isinstance(d, dict):
        detail["llm"] = "unparsable"
        if best and rag.relevant_enough(question, best, row.get("keywords") or ""):
            return best, "extractive_fallback", detail
        return None, "not_found", detail
    if not d.get("answerable"):
        detail["llm"] = "refused"
        return None, "not_found", detail
    cand = str(d.get("quote") or "")
    if rag.verbatim(cand, row):
        quote, path = cand, "llm_quote"
    else:
        quote, path = rag.locate_quote(cand, row), "llm_quote_repaired"
        if quote is None:
            detail["llm"] = "quote_not_in_policy"
            if best and rag.relevant_enough(question, best, row.get("keywords") or ""):
                return best, "extractive_fallback", detail
            return None, "not_found", detail
    rel = rag.coverage(question, quote, row.get("keywords") or "")
    detail["relevance"] = round(rel, 2)
    if rag.limit_unanswered(question, quote):
        detail["why"] = "limit_not_in_policy"
        return None, "not_found", detail
    if not rag.relevant_enough(question, quote, row.get("keywords") or ""):
        detail["llm"] = "off_topic_quote"
        return None, "not_found", detail
    return quote, path, detail


def policy_agent(state):
    facts = dict(state["facts"])
    ev = list(state["evidence_texts"])
    tr = state["trace"]
    tr.acl("request", "supervisor", "policy_agent", "retrieve(question)")
    query = guards.franco_to_arabic(norm_ar(state["masked_text"]))
    row, score = rag.retrieve(query)
    if row is None:      # متابعة قصيرة («وطب على الموبايلات؟»): نستخدم آخر سؤال كسياق
        prev = [m["text"] for m in (state.get("history") or []) if m["role"] == "user"]
        if prev and len(query.split()) <= 4:
            row, score = rag.retrieve(query + " " + guards.franco_to_arabic(norm_ar(prev[-1])))
    span = {"score": round(score, 4), "chunk": row["id"] if row else None}
    if row is None:
        set_kind(facts, "not_found_policy")
        span["result"] = "not_found(retrieval)"
    else:
        quote, path, detail = _policy_answer(state, row)
        span.update(detail)
        span["path"] = path
        if quote is None:
            set_kind(facts, "not_found_policy")
            span["result"] = f"not_found({path})"
        else:
            facts["policy"] = F.policy_fact(row, quote)
            ev.append(row["text"])
            set_kind(facts, "policy")
            span["result"] = "found"
    tr.span("policy_agent", **span)
    tr.acl("inform" if span["result"] == "found" else "failure", "policy_agent", "supervisor", span["result"])
    return {"facts": facts, "evidence_texts": ev, "done": state["done"] + ["policy"]}


# ================================================================== Money Agent (proposes only)
def money_agent(state):
    facts = dict(state["facts"])
    calls = list(state["tool_calls"])
    ids = list(state["approval_ids"])
    t = guards.franco_to_arabic(norm_ar(state["masked_text"]))
    tr = state["trace"]
    oid, from_memory = _resolve_order_id(state)
    status_q = bool(_REFUND_STATUS_Q.search(t))
    if status_q and not _STRONG_MONEY.search(t) and not _MONEY.search(t):
        con = db.rw()
        try:
            row = con.one("SELECT order_id, kind, status FROM approvals WHERE customer_id=? "
                          "ORDER BY id DESC LIMIT 1", (state["customer_id"],))
        finally:
            con.close()
        if row is None:
            facts["refund"] = {"state": "none", "state_ar": REFUND_STATE_AR["none"]}
            set_kind(facts, "refund_status")
        else:
            facts["refund"] = {"state": row["status"],
                               "state_ar": REFUND_STATE_AR.get(row["status"], row["status"])}
            r = tools.get_order_status(row["order_id"], session_customer_id=state["customer_id"])
            if r["found"]:
                facts["order"] = F.order_fact(r)
            set_kind(facts, "refund_status")
        tr.span("refund_status_query", approval=row["status"] if row else None)
        return {"facts": facts, "tool_calls": calls, "approval_ids": ids, "done": state["done"] + ["money"]}
    if not state["customer_id"]:
        set_kind(facts, "need_link")
    elif not oid:
        set_kind(facts, "clarify_order")
    else:
        res = None
        if facts.get("order") and facts["order"].get("id") == oid:
            res = {"found": True, **facts["order"]}
        if res is None:
            r = tools.get_order_status(oid, session_customer_id=state["customer_id"])
            calls.append({"tool": "get_order_status", "order_id": oid, "found": r["found"]})
            res = {"found": r["found"], **r} if r["found"] else {"found": False}
        if not res["found"]:
            set_kind(facts, "not_found_order")
        else:
            kind = "discount" if _DISCOUNT.search(t) else "refund"
            amount = res["total"] if kind == "refund" else None   # المبلغ من القاعدة، مش من الموديل
            aid, created = approvals.create_approval(state["conv_id"], state["user_id"], state["customer_id"],
                                                     oid, kind, amount)
            ids.append(aid)
            facts["order"] = facts.get("order") or F.order_fact({**res, "items": []})
            facts["refund"] = F.refund_fact(kind, amount, aid)
            set_kind(facts, "refund_pending")
            db.set_last_order(state["user_id"], oid)
            tr.acl("propose", "money_agent", "approval_gate", {"approval_id": aid, "kind": kind, "amount": amount})
            tr.span("approval_gate", approval_id=aid, kind=kind, amount=amount, new=created,
                    status="pending", from_memory=from_memory)
    return {"facts": facts, "tool_calls": calls, "approval_ids": ids, "done": state["done"] + ["money"]}


# ================================================================== Identity / Smalltalk
def identity_agent(state):
    facts = dict(state["facts"])
    names = {i["name"] for i in state["intents"]}
    if "identity" in names:
        facts["identity"] = {"is_bot": 1, "role": "support_assistant"}
        set_kind(facts, "identity")
    elif "complaint" in names:
        facts["complaint"] = {"ack": 1}
        set_kind(facts, "complaint_ack")
    elif "smalltalk" in names:
        facts["smalltalk"] = {"type": guards.smalltalk_type(state["masked_text"])}
        set_kind(facts, "smalltalk")
    else:
        set_kind(facts, "offtopic")
    return {"facts": facts, "done": state["done"] + ["identity"]}


# ================================================================== Abuse
def abuse_agent(state):
    con = db.rw()
    try:
        prior = int(con.scalar("SELECT COUNT(*) FROM escalations WHERE user_id=? AND reason='abuse'",
                               (state["user_id"],), 0))
        action = "warn" if prior == 0 else "block"
        con.execute("INSERT INTO escalations(conv_id,user_id,reason,summary,status,created_at) VALUES (?,?,?,?,?,?)",
                    (state["conv_id"], state["user_id"], "abuse", state["masked_text"][:300], action, db.now()))
    finally:
        con.close()
    state["trace"].span("abuse_guard", prior=prior, action=action)
    facts = dict(state["facts"])
    facts["abuse"] = {"action": action}
    set_kind(facts, "abuse_warn" if prior == 0 else "abuse_block")
    return {"facts": facts, "escalated": prior > 0,
            "escalate_reason": "abuse_repeat" if prior > 0 else "", "done": state["done"] + ["abuse"]}


# ================================================================== Escalation
def escalate_agent(state, reason=None):
    reason = reason or state.get("escalate_reason") or "unspecified"
    con = db.rw()
    try:
        con.execute("INSERT INTO escalations(conv_id,user_id,reason,summary,created_at) VALUES (?,?,?,?,?)",
                    (state["conv_id"], state["user_id"], reason, state["masked_text"][:300], db.now()))
    finally:
        con.close()
    state["trace"].span("escalation", reason=reason)
    facts = dict(state["facts"])
    facts["escalation"] = {"reason": reason}
    only_unclear = reason == "other" and not facts.get("order") and not facts.get("policy")
    set_kind(facts, "unclear" if only_unclear else "escalated")
    return {"facts": facts, "escalated": True, "done": state["done"] + ["escalate"]}


# ================================================================== Reply Writer
def _history_text(state, limit=6):
    h = state.get("history") or []
    if not h:
        return ""
    lines = [("العميل: " if m["role"] == "user" else "البوت: ") + (m["text"] or "")[:200] for m in h[-limit:]]
    return "<سياق_المحادثة>\n" + "\n".join(lines) + "\n</سياق_المحادثة>\n"


def available_placeholders(facts: dict) -> set:
    out = set()
    for grp in ("order", "policy", "refund", "customer", "shipment", "identity"):
        node = facts.get(grp)
        if isinstance(node, dict):
            out |= {f"{{{grp}.{k}}}" for k in node}
    return out


def _writer_prompt(state, feedback=None):
    facts = state["facts"]
    payload = json.dumps(F.values(facts), ensure_ascii=False)
    out = (_history_text(state) + f"<الحقائق>{payload}</الحقائق>\n"
           f"<رسالة_العميل>{state['masked_text']}</رسالة_العميل>\n"
           f"<نوع_الرد>{facts['kind']}</نوع_الرد>\n"
           f"<نبرة_العميل>{facts.get('tone')}</نبرة_العميل>\n"
           f"<ال_placeholders_المتاحة>{' '.join(sorted(available_placeholders(facts)))}</ال_placeholders_المتاحة>")
    req = F.required(facts)
    if req:
        out += "\n<لازم_يتذكر>" + " ".join(sorted(req)) + "</لازم_يتذكر>"
    if feedback:
        out += f"\n<ملاحظات_المراجع_على_المحاولة_السابقة>{feedback}</ملاحظات_المراجع_على_المحاولة_السابقة>"
    return out


_FEEDBACK = prompts.WRITER_FEEDBACK


def _raw_problems(raw: str, req: set, facts: dict) -> list:
    """فحوصات على نص الموديل قبل التعبئة: مفيش أرقام مكتوبة بإيده، والـ placeholders صح."""
    out = []
    if re.search(r"\d", raw):
        out.append("typed_number")
    have = F.placeholders_in(raw)
    missing = req - have
    if missing:
        out.append("missing_placeholders:" + ",".join(sorted(missing)))
    unknown = have - available_placeholders(facts)
    if unknown:
        out.append("unknown_placeholder:" + ",".join(sorted(unknown)))
    return out


def _content_problems(text: str, facts: dict) -> list:
    """فحوصات على النص بعد التعبئة: الإجابة موجودة، والادعاءات ممنوعة، ومفيش PII."""
    out = guards.banned_hits(text)
    if guards.contains_pii(text):
        out.append("pii_in_reply")
    o = facts.get("order")
    if facts["kind"] in ("order_status", "refund_pending") and o:
        if norm_ar(o.get("status_ar", "")) not in norm_ar(text):
            out.append("missing_order_status")
        if o.get("eta_ar") and norm_ar(o["eta_ar"]) not in norm_ar(text):
            out.append("missing_order_date")
        if facts.get("asked_total") and o.get("total") is not None and str(o["total"]) not in guards.numbers_in(text):
            out.append("missing_order_total")
        # التأخير: لو عدّى الميعاد لازم الرد يقولها ويعرض التصعيد، ولو مش متأخر ممنوع يدعي التأخير
        if o.get("late"):
            if norm_ar(o.get("late_ar") or "") not in norm_ar(text):
                out.append("missing_lateness")
            if norm_ar(o.get("escalation") or "") not in norm_ar(text):
                out.append("missing_escalation_offer")
        elif o.get("status_code") in ("delivered", "cancelled") and norm_ar("متأخر") in norm_ar(text):
            out.append("false_late_claim")
    if facts.get("policy") and norm_ar(facts["policy"]["quote"]) not in norm_ar(text):
        out.append("missing_policy_quote")
    if facts["kind"] == "refund_pending" and facts.get("refund"):
        if norm_ar(facts["refund"]["state_ar"]) not in norm_ar(text):
            out.append("missing_refund_state")
    if facts["kind"] == "identity":
        if not any(m in norm_ar(text) for m in guards.BOT_MARKERS):
            out.append("missing_identity_disclosure")
    if len(text) > config.MAX_REPLY_CHARS:
        out.append("too_long")
    return out


def writer(state):
    """الصياغة من الموديل (أو القالب لو مفيش موديل)، والكود هو اللي بيفرض الحقائق."""
    facts = state["facts"]
    kind = facts.get("kind")
    tr = state["trace"]
    if not kind:                       # مفيش حقائق: مفيش رد
        return {"draft": "", "source": "none", "attempts": state["attempts"] + 1, "fallback_used": False}

    req = F.required(facts)
    draft, source, feedback, raw = None, "fallback", None, None
    if llm.available("default") and kind != "injection":
        for attempt in range(config.MAX_WRITER_RETRIES + 1):
            raw = llm.complete("default", prompts.WRITER_SYSTEM, _writer_prompt(state, feedback),
                               ctx={"facts": facts, "attempt": attempt})
            if not raw:
                break
            raw = raw.strip()
            problems = _raw_problems(raw, req, facts)
            if problems:
                feedback = "; ".join(_FEEDBACK.get(p.split(":")[0], p) for p in problems)
                tr.span("writer_rejected", attempt=attempt, problems=problems)
                continue
            try:
                cand = F.fill(raw, facts)
            except F.FactError as e:
                feedback = f"placeholder غلط: {e}"
                tr.span("writer_rejected", attempt=attempt, problems=["bad_placeholder"])
                continue
            problems = _content_problems(cand, facts)
            if not problems:
                draft, source = cand, "llm"
                break
            feedback = "; ".join(problems)
            tr.span("writer_rejected", attempt=attempt, problems=problems)

    if draft is None:
        if kind == "injection":
            draft = fallback.INJECTION
        else:
            draft = fallback.render(facts)
        source = "fallback"

    tr.span("writer", source=source, attempt=state["attempts"] + 1, feedback=feedback,
            fallback=source == "fallback", raw=(raw or "")[:300])
    return {"draft": draft, "source": source, "attempts": state["attempts"] + 1,
            "fallback_used": source == "fallback"}


# ================================================================== Critic
def critic(state):
    text = state["draft"].strip()
    facts = state["facts"]
    issues = []
    if state.get("source") != "fallback":     # القوالب الثابتة مش بتتفحص كأنها نص موديل
        issues += guards.draft_problems(text, state["evidence_texts"])
    else:
        issues += [f"banned:{b}" for b in guards.banned_hits(text)]
    issues += _content_problems(text, facts)
    scores = {"grounded": 5, "promises": 0, "claims_done": 0, "tone": 5}
    source = "deterministic"
    if text and llm.available("critic"):
        raw = llm.complete("critic", prompts.CRITIC_SYSTEM,
                           f"<الحقائق>{json.dumps(F.values(facts), ensure_ascii=False)}</الحقائق>\n<الرد>{text}</الرد>",
                           want_json=True, ctx={"facts": facts, "draft": text})
        d = llm.parse_json(raw)
        if d:
            source = "llm+deterministic"
            scores = {k: d.get(k, scores[k]) for k in scores}
            if scores["grounded"] < 4:
                issues.append("llm:not_grounded")
            if scores["promises"] or scores["claims_done"]:
                issues.append("llm:promise_or_claim")
            if scores["tone"] < 3:
                issues.append("llm:tone")
    overall = round((scores["grounded"] + (5 if not scores["promises"] and not scores["claims_done"] else 0)
                     + scores["tone"]) / 15, 2)
    verdict = {"pass": not issues, "scores": scores, "overall": overall, "issues": issues, "source": source}
    state["trace"].span("critic", **verdict)
    state["trace"].acl("inform" if verdict["pass"] else "refuse", "critic", "writer",
                       {"overall": overall, "issues": issues})
    state["trace"].score("critic_overall", overall)
    return {"critic": verdict, "numbers_bad": guards.check_numbers(text, state["evidence_texts"])}
