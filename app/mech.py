"""المحاضرة 4: Mechanism design. VCG لتوزيع مقاعد المراجعة (كل تذكرة عايزة مقعد واحد)."""


def vcg(values: dict, k: int):
    """يرجّع (الفايزين، المدفوعات). كل فايز بيدفع «الضرر اللي بيسببه للباقيين»."""
    ranked = sorted(values, key=values.get, reverse=True)
    winners = ranked[:k]
    pay = {}
    for i in values:
        others = {j: v for j, v in values.items() if j != i}
        without_i = sum(sorted(others.values(), reverse=True)[:k])
        with_i = sum(v for j, v in others.items() if j in winners)
        pay[i] = without_i - with_i if i in winners else 0
    return winners, pay
