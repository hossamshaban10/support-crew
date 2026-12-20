"""المحاضرة 3: Contract Net. الـ Supervisor بيعمل cfp، وكل Agent متخصص بيقدّم bid،
   والـ bid هو الـ expected utility للرد التلقائي (القسم 6.3 في وثيقة التصميم):
       EU(auto) = p·B − (1−p)·L        مقابل        EU(human) = B − C
   الـ Agent بيكسب المهمة لو EU(auto) > EU(human). الفلوس مفيهاش مزايدة: بوابة بشرية دايماً."""
from . import config
from .labels import CONTRACT_NET_WHY

BIDDER = {"order_query": "order", "policy": "policy", "identity": "identity", "smalltalk": "identity",
          "complaint": "identity"}


def award(intents: dict):
    B, C = config.VALUE_OK, config.HUMAN_COST
    human = B - C
    table, plan, reasons = [], [], []
    for name, conf in intents.items():
        if name == "handoff":
            reasons.append("handoff")
            table.append({"intent": name, "bidder": "human", "eu_auto": None, "eu_human": human,
                          "award": "human", "why": CONTRACT_NET_WHY["handoff"]})
        elif name == "abuse":
            plan.append("abuse")
            table.append({"intent": name, "bidder": "abuse_guard", "eu_auto": None, "eu_human": human,
                          "award": "abuse_guard", "why": CONTRACT_NET_WHY["abuse"]})
        elif name == "other":
            # موضوع برّه المحل: نرد باختصار ونرجّع المحادثة، مش تصعيد (spec §4.7)
            plan.append("identity")
            table.append({"intent": name, "bidder": "identity", "eu_auto": None, "eu_human": human,
                          "award": "identity", "why": CONTRACT_NET_WHY["other"]})
        elif name == "complaint":
            # شكوى من غير طلب تحويل صريح = رد بتعاطف + توجيه، مش تصعيد. «other» = موضوع برّه: نرد باختصار ونرجّع المحادثة.
            L = 15.0
            eu = conf * B - (1 - conf) * L
            won = eu > human
            table.append({"intent": name, "bidder": "identity", "confidence": round(conf, 2), "eu_auto": round(eu, 2),
                          "eu_human": human, "award": "identity" if won else "human",
                          "why": CONTRACT_NET_WHY["complaint"] if won else CONTRACT_NET_WHY["low_conf"]})
            if won:
                plan.append("identity")
            else:
                reasons.append(f"low_confidence:{name}")
        elif name == "refund":
            plan.append("money")
            table.append({"intent": name, "bidder": "money", "eu_auto": None, "eu_human": human, "award": "human_gate",
                          "why": CONTRACT_NET_WHY["money"]})
        else:
            L = config.LOSS[name]
            eu = conf * B - (1 - conf) * L
            won = eu > human
            table.append({"intent": name, "bidder": BIDDER[name], "confidence": round(conf, 2), "eu_auto": round(eu, 2),
                          "eu_human": human, "min_conf": round((human + L) / (B + L), 3), "award": BIDDER[name] if won else "human"})
            if won:
                plan.append(BIDDER[name])
            else:
                reasons.append(f"low_confidence:{name}")
    order = ["abuse", "identity", "order", "policy", "money"]
    plan = [s for s in order if s in plan]
    if reasons:
        plan.append("escalate")
    return plan, reasons, table
