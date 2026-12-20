"""المحاضرة 4: VCG لتوزيع k مقعد مراجعة. الكود الفعلي في app/mech.py (بيستخدمه الـ dashboard)."""
from app.mech import vcg  # noqa: F401

if __name__ == "__main__":
    print(vcg({"T1": 9, "T2": 6, "T3": 2}, 2))   # (['T1','T2'], {'T1':2,'T2':2,'T3':0})
