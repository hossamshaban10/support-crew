# CHANGELOG

## v2.1.0

### Fixed
- **Upgrade trap:** a v1.2 database file at the same path used to fail on the first query with
  `sqlite3.OperationalError: no such column: placed_at`. `db.ensure_ready()` now validates the real
  columns before creating anything and raises `SchemaTooOld` naming the file, the missing columns and
  the fix (`python -m scripts.reset_db`). Eval/test databases are schema-suffixed
  (`support_eval_v2.db`, `support_tests_v2.db`) so a stale file is never opened by accident.
- **Stale seed date:** `SEED_TODAY` defaulted to a fixed 2026-12-20, so demo data aged. It now
  defaults to today in `Africa/Cairo`; the env still pins it. `eval/run_eval.py` regenerates
  `eval/cases.jsonl` from the same seed and reference date on every run (`--no-rebuild-cases` opts out).

### Added
- **Late-order rule:** for shipped/processing/delayed orders whose expected date has passed, the tool
  returns `late` + `days_late`, facts carry `{order.late_ar}` and `{order.escalation}` (both required
  in the reply), the critic rejects a late order that hides the delay and a delivered/cancelled order
  that claims to be late. 6 new eval cases (256 total), 5 new unit tests.
- `--limit N` on `run_eval` (spread across categories, stateful follow-ups excluded), `--concurrency K`
  (one seeded DB copy per worker; sequential on Postgres) and `--rpm` (default 15, token bucket on every
  model call) for live free-tier spot checks.
- `scripts/reset_db.py` — delete and rebuild the database (SQLite or Postgres).

### Measured (this machine)
- eval v2: 256/256 offline and 256/256 stub, routing 140/140, invariants 0 — on SQLite and Postgres 16.2.
- pytest: 126 passed on SQLite; 125 passed + 1 skipped (SQLite-only test) on Postgres.
- RAG unchanged: precision 0.94, recall 0.922, F1 0.931, hit@1 42/47 at 0.45.
- Legacy v1.2 file: 83/100, invariants 0.
- Spot check: `--limit 30 --concurrency 3` → 29/29 (one stateful follow-up dropped by design).

### Not tested
- Live Gemini/Groq (no keys), Telegram, Vercel/Neon, `EMBEDDER=e5`, pgvector SQL search, Docker.


## v2.0.0

### Added
- Deterministic realistic seed generator: 305 customers, 1,215 orders, 3,021 items, 150 products in
  12 categories, 947 shipments, 2,594 shipment events, 86 Arabic policy chunks, 60 historical cases.
- Facts payload + placeholder contract: agents return facts; the writer may only emit placeholders;
  any draft with a typed digit is rejected and retried, then replaced by the offline fallback.
- `app/fallback.py` as the single home for user-facing Arabic templates, plus
  `eval/lint_replies.py` (CI gate) proving nothing else hard-codes a reply.
- Hybrid retrieval (n-gram coverage + hashed embeddings, optional multilingual-e5-small), pgvector
  column on Postgres, `eval/rag_cases.jsonl` (70 labelled cases) and `eval/run_rag_eval.py` with a
  threshold sweep.
- `refund_status` replies ("did you refund me?") read the real approval state instead of opening a
  new request; off-topic messages are steered back instead of escalated; complaints get empathy
  unless the customer asks for a human or claims a prior promise (then escalate).
- Full phone + 4-digit demo secret linking with rate limiting and audit.
- Animated RTL chat with a live approval card, reviewer dashboard with risk badge, VCG slot, trace
  timeline, tabs, count-up, toasts, dark/light, reduced-motion.
- `eval/cases.jsonl` 250 cases, `eval/dynamic_check.py`, `scripts/pg_run.py` (real Postgres 16 via
  pgserver), 121 unit tests, CI workflow with lint + eval + RAG + dynamic checks.

### Changed
- Reviewer approval now writes an `audit_log` row; outbox rows carry a `kind`.
- `eval/run_eval.py` reports per-category rates, routing accuracy and invariant counters.

### Measured
- eval v2: 250/250 offline and 250/250 stub, on SQLite and Postgres 16.2; invariants 0.
- RAG: precision 0.94, recall 0.922, F1 0.931, hit@1 42/47 at threshold 0.45.
- v1.2 legacy suite: 83/100 (stale expectations documented in README §7.3).

## v1.2.0
- 100-case eval, 89 independent cases, 40 unit tests, HMAC approval gate, SQLite/Postgres adapter,
  Vercel files, static chat + reviewer pages.
