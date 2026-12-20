"""يشغّل Postgres 16 محلياً (pgserver) وبعدين الـ eval والاختبارات عليه — نفس الكود، قاعدة تانية.

التشغيل: python -m scripts.pg_run
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    import pgserver
    srv = pgserver.get_server(tempfile.mkdtemp(prefix="pgdata-"))
    uri = srv.get_uri()
    print("postgres:", uri, flush=True)
    env = dict(os.environ, DATABASE_URL=uri, ALLOW_DB_RESET="1")
    out = {}
    runs = [
        ("eval_offline", ["-m", "eval.run_eval", "--json-out", "eval/results_postgres.json",
                          "--md-out", "eval/RESULTS_postgres.md"], {}),
        ("eval_stub", ["-m", "eval.run_eval", "--json-out", "eval/results_postgres_stub.json",
                       "--md-out", "eval/RESULTS_postgres_stub.md"], {"LLM_PROVIDER": "stub"}),
        ("pytest", ["-m", "pytest", "-q"], {}),
    ]
    for name, args, extra in runs:
        e = dict(env, **extra)
        print("==", name, flush=True)
        r = subprocess.run([sys.executable] + args, cwd=ROOT, env=e, capture_output=True, text=True)
        out[name] = {"code": r.returncode, "out": (r.stdout or "")[-2500:], "err": (r.stderr or "")[-1500:]}
        print(out[name]["out"][-900:], flush=True)
        if r.returncode != 0:
            print(out[name]["err"][-900:], flush=True)
    (ROOT / "verification").mkdir(exist_ok=True)
    (ROOT / "verification" / "pg_run.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if all(v["code"] == 0 for v in out.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
