"""المحاضرة 4: لعبة الفحص (عميل صادق/محتال × محل يوافق/يتحقق) ورياضيات المبدأ indifference."""

# (utility العميل، utility المحل). الصفوف: صادق/محتال. الأعمدة: Approve/Verify
A = [[0, -1], [60, -50]]          # العميل
B = [[0, -10], [-100, -10]]       # المحل


def mixed_2x2(A, B):
    """يرجّع (p, q): p = احتمال الصف الأول (صادق)، q = احتمال العمود الأول (Approve)."""
    p = (B[1][1] - B[1][0]) / (B[0][0] - B[1][0] - B[0][1] + B[1][1])
    q = (A[1][1] - A[0][1]) / (A[0][0] - A[0][1] - A[1][0] + A[1][1])
    return p, q


def pure_equilibria(A, B):
    eq = []
    for i in range(2):
        for j in range(2):
            if A[i][j] >= A[1 - i][j] and B[i][j] >= B[i][1 - j]:
                eq.append((i, j))
    return eq


if __name__ == "__main__":
    print("pure NE:", pure_equilibria(A, B))
    p, q = mixed_2x2(A, B)
    print(f"mixed NE: نسبة الاحتيال f = {1 - p:.0%} · احتمال التحقق v = {1 - q:.1%}")
    print("عتبة الاحتيال = تكلفة التحقق ÷ الخسارة =", 10 / 100)
