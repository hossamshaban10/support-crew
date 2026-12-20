"""رسم حد الثقة الأدنى للرد التلقائي مقابل الضرر L (القسم 6.3): p* = (B - C + L) / (B + L)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

B, C = 10, 5
Ls = list(range(0, 601, 5))
ps = [(B - C + L) / (B + L) for L in Ls]
plt.figure(figsize=(6, 3.6))
plt.plot(Ls, ps)
for L, lab in [(20, "order"), (50, "policy"), (500, "money")]:
    p = (B - C + L) / (B + L)
    plt.scatter([L], [p]); plt.annotate(f"{lab} {p:.2f}", (L, p), textcoords="offset points", xytext=(6, -12))
plt.xlabel("harm of a wrong auto-reply (L)"); plt.ylabel("min confidence for auto-reply")
plt.ylim(0.4, 1.02); plt.grid(alpha=.3); plt.tight_layout()
plt.savefig("game/threshold.png", dpi=150)
print("saved game/threshold.png")
