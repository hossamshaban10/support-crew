"""يمسح قاعدة البيانات ويعيد بناءها من الصفر (نفس البذرة، نفس التاريخ المرجعي).

التشغيل: python -m scripts.reset_db
بيحتاج ALLOW_DB_RESET=1 لـ Postgres (السكريبت بيحطه لوحده لو مش متحدد).
"""
import os

os.environ.setdefault("ALLOW_DB_RESET", "1")

from app import config, db  # noqa: E402


def main():
    print("db:", config.DATABASE_URL or db.db_path())
    print("reference date:", config.SEED_TODAY)
    db.init_db(reset=True)
    counts = db.seed()
    chunks = db.index_policies()
    print("seeded:", counts)
    print("policy chunks:", chunks)


if __name__ == "__main__":
    main()
