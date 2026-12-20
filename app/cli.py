"""شات في التيرمنال من غير Telegram:  python -m app.cli [C1..C5]"""
import sys
from . import db, graph

if __name__ == "__main__":
    db.init_db()
    cust = sys.argv[1] if len(sys.argv) > 1 else "C1"
    db.set_session("cli", cust)
    print(f"مربوط كـ {cust}. اكتب رسالتك (Ctrl+C للخروج)")
    while True:
        try:
            t = input("أنت: ")
        except (EOFError, KeyboardInterrupt):
            break
        print("البوت:", graph.handle_message("cli", t)["reply"])
