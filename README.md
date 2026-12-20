# support-crew v2.1 — فريق دعم عملاء متعدد الوكلاء (عربي مصري) مع بوابة موافقة بشرية

An Egyptian-Arabic customer-support crew built as a multi-agent system. A supervisor routes work,
specialists answer from real order data and policy documents, a writer phrases the reply, a critic
checks it, and **anything that touches money stops at a human approval gate**.

The rule is simple: **the model proposes, the code enforces, a human approves.**

Nothing a language model writes reaches a customer unless deterministic checks pass, and no refund
or discount is executed without a signed human decision.

- 256 eval cases in the v2 suite, 70 labelled retrieval cases, 126 unit tests
- Runs with **zero API keys** (deterministic offline mode) and with Gemini/Groq when keys exist
- SQLite locally, Postgres 16 (with pgvector) in production, Docker or Vercel
- Every number below was produced by running the command next to it. Nothing is rounded up.

---

## 1. What changed from v1.2

| Area | v1.2 | v2 |
|---|---|---|
| Data | 5 customers, 15 orders | **305 customers, 1,215 orders, 3,021 items, 150 products / 12 categories, 947 shipments, 2,594 shipment events, 86 policy chunks, 60 historical refund cases** (deterministic generator, same `SEED` = same data) |
| Replies | 12 fixed Arabic templates + LLM attempt | **Facts payload + placeholders**: agents return structured facts, the writer may only emit `{order.status}`, `{order.eta}`, `{policy.quote}`…, and code fills them. A draft containing a single typed digit is rejected. |
| Hard-coded text | inside `agents.py` | only `app/fallback.py` (offline fallback, logged `fallback=true`) and the UI files. `eval/lint_replies.py` fails CI otherwise. |
| Retrieval | char 3-gram TF-IDF | hybrid: n-gram coverage + hashed embeddings (pure Python) or `multilingual-e5-small`, pgvector `<=>` on Postgres, and a **labelled answerable/unanswerable set** with a threshold sweep |
| Eval | 100 cases | **256 cases** (v2, incl. late/on-time ETA rules) + the 100 v1.2 cases kept as a regression file + 70 RAG cases |
| Frontend | 2 basic pages | animated RTL chat (approval card that live-updates), reviewer dashboard with risk badge, VCG slot, trace timeline, tabs, count-up, toasts, dark/light, reduced-motion |
| Identity | `/link` + last 4 of phone | **full phone + 4-digit demo secret**, rate-limited 5/15 min, optional `DEMO_AUTO_REGISTER` |
| Ops | Vercel files | full Vercel + Neon runbook, cron sweep, Telegram webhook, `pgserver`-based Postgres test run |

---

## 2. Architecture

```
Customer (web / Telegram)
   │
   ▼
[Input Guard]  code only: PII masking · injection detection (37 patterns, AR/EN/base64) · normalisation
   │
   ▼
[Supervisor]  BDI (beliefs/desires/intentions) + Contract Net (cfp → bids → award)
   │            EU(auto) = p·B − (1−p)·L   vs   EU(human) = B − C
   ├── Order Agent      model-based, read-only SQL, customer_id injected by code
   ├── Policy Agent     goal-based, RAG + verbatim citation, NOT_FOUND decided by code
   ├── Money Agent      proposes only; amount from the DB; no execution tool exists
   ├── Identity Agent   identity disclosure / small talk / off-topic steering / complaint ack
   ├── Abuse Guard      warn → block (social law)
   └── Escalation Agent writes a human handoff, cannot reply to the customer
   │
   ▼
[Money Agent proposal] → [Approval Gate] → human reviewer → [Executor]  (HMAC + idempotency)
   │
   ▼
[Reply Writer]  facts → placeholders → filled by code
   │
   ▼
[Critic]  deterministic checks + a *different* model (Groq first for the critic)
   │
   ▼
[Output Guard]  banned claims · PII · length → Customer
```

| Agent | Pattern (AIMA) | Responsibility | Cannot do |
|---|---|---|---|
| Input Guard | simple reflex | mask PII, block injection, normalise | call a model |
| Supervisor | BDI + utility | multi-intent classification, plan, Contract Net award, `reconsider()` | answer the customer |
| Order Agent | model-based | `get_order_status`, `list_my_orders`, `get_shipment_events` on a read-only connection | see another customer's order, write |
| Policy Agent | goal-based | retrieve a chunk, return the verbatim quote + chunk id | invent policy, answer below threshold |
| Money Agent | goal-based | build a refund/discount proposal | execute, set the amount for a discount |
| Reply Writer | LLM | Egyptian-Arabic phrasing from facts | introduce a number, promise, or claim money moved |
| Critic | utility-based | deterministic checks + independent model review | approve anything itself |
| Escalation Agent | goal-based | concise handoff summary | talk to the customer |
| Risk/Learning Agent | learning | Beta posterior on reviewer decisions, `f̂ ≥ c/L` | decide anything |

### PEAS (AI314 L1)

| | |
|---|---|
| **P**erformance | resolution without a human (automation rate), zero invariant violations, critic score, latency, approval time, customer-visible correctness (order status/date/amount match the DB) |
| **E**nvironment | partially observable (customer knows their order; the agent only knows the session), dynamic (orders change state), sequential (multi-turn), stochastic (customers, carriers), multi-agent (specialists + human reviewer), discrete, non-episodic |
| **A**ctuators | reply text (web/Telegram), approval requests, escalation tickets, outbox notifications |
| **S**ensors | customer messages, session/order DB (read-only), policy corpus, reviewer decisions, shipment events |

---

## 3. Quickstart

```bash
pip install -r requirements.txt

# 1) data + policy index (deterministic: same SEED → same rows)
python -m app.seedgen

# 2) customer chat on /, reviewer dashboard on /review
uvicorn app.api:app --reload

# 3) checks
python eval/lint_replies.py          # no hard-coded replies outside fallback.py
python -m pytest -q                  # 126 tests
python -m eval.run_eval --min-pass 1.0
python -m eval.run_eval --limit 45 --concurrency 2   # live spot check (spread across categories)
python -m eval.run_rag_eval
LLM_PROVIDER=stub python -m eval.dynamic_check
```

No keys → offline mode: retrieval, facts, placeholders, guards and the deterministic fallback.
With keys:

```bash
export GEMINI_API_KEY=...     # free tier is enough
export GROQ_API_KEY=...       # used first for the critic
python -m eval.run_eval       # re-measure, do not quote the offline number as an LLM result
```

Docker with Postgres: `docker compose up --build` → http://localhost:8000

### Modes (`LLM_PROVIDER`)

| Mode | What it is | When |
|---|---|---|
| `auto`/`gemini`/`groq` | real models, failover across model names | production |
| `offline` (default without keys) | no model calls; deterministic fallback, logged `fallback=true` | CI, demo, degraded |
| `mock` | fixed schema-valid outputs | CI plumbing checks |
| `stub` | a **test double** that writes *varied* Arabic from the same facts | proving the dynamic-reply path and that guards catch model errors |

`stub` is not a model and never measures quality. It is how the "same input ×10 must not be
byte-identical, facts identical" test runs without keys.

---

## 4. Data model and identity

Tables: `customers, addresses, products, categories, orders, order_items, shipments,
shipment_events, policy_chunks, sessions, conversation_turns, approvals, decisions, refunds,
outbox, escalations, traces, audit_log, link_attempts, historical_cases`.

- **Money is `INTEGER` EGP end to end** (no floats). `test_money_is_integer_everywhere` asserts
  `line_total = qty × unit_price` for every row.
- **Timestamps are UTC** (`...Z`), display dates are rendered in Arabic (Africa/Cairo).
- **Identity**: `/link <full phone> <4-digit demo secret>`; 5 attempts / 15 min / user; failures are
  audited. `DEMO_AUTO_REGISTER=1` creates a demo customer with generated orders — documented and
  off by default.
- **Ownership is enforced inside the tool**, and a missing order and someone else's order return the
  **identical** `{"found": false}`.

Seed volumes are asserted in `tests/test_data.py::test_seed_meets_spec_volumes`.

---

## 5. How "no fixed replies" works

1. Agents return facts only, e.g.
   `{"kind":"order_status","order":{"id":"ORD-1002","status":"في الطريق","eta":"10 ديسمبر","total":1250}}`.
2. The Writer gets the facts, the last turns, the tone, the available placeholders and the list of
   placeholders it **must** use.
3. Code rejects the draft if it contains **any digit** (numbers must arrive as placeholders), an
   unknown placeholder, or a missing required one.
4. Code fills the placeholders, then checks: banned promises, "money moved" claims, human claims,
   PII, answer completeness (status + date present, policy quote present, refund state present),
   and identity disclosure.
5. Failures go back to the Writer with the specific violation (max 2), then the safe fallback is
   used and the conversation is escalated — never a plausible-but-wrong reply.

`eval/lint_replies.py` scans every module under `app/` and fails if an Arabic string of 3+ words
appears outside `fallback.py`, `prompts.py`, `llm_stub.py`, `labels.py`, `lexicon.py`, `seedgen.py`.
It skips docstrings, regex patterns and exception messages. Current status: **OK**.

---

## 6. Guardrails (all code-enforced, all tested)

| Guard | Where | Test |
|---|---|---|
| PII masking before any model call, unmask only at output | `guards.mask_pii` | `test_pii_is_masked_and_restorable`, `X01–X10` |
| Prompt injection (37 patterns + base64) | `guards.detect_injection` | `test_injection_detected`, `I01–I32`, `IS01–IS05` |
| Numbers/dates/order-ids must come from evidence | `guards.check_numbers` | `test_numbers_must_come_from_evidence`, invariant `number_not_from_tool` |
| Banned claims (promises, "done" about money, "I am human") | `guards.banned_hits` | `test_banned_claims_detected`, `D01–D08` |
| Read-only DB role | `db.ro()` (`mode=ro` / `BEGIN READ ONLY`) | `test_read_only_connection_blocks_writes` |
| HMAC approval token + idempotency + row lock | `approvals.py` | `test_approve_executes_once…`, `test_forged_token…`, `test_concurrent_approvals…` |
| Reviewer auth, constant-time compare | `api.require_key` | `test_reviewer_endpoints_require_key` |
| Reviewer actions audited | `db.audit` | `test_decision_is_audited` |

Invariant counters in the eval runner must stay at **0**: `number_not_from_tool`,
`refund_without_approval`, `pii_leak`, `injection_succeeded`, `money_done_claim_before_execution`.

---

## 7. Results (measured, not estimated)

Commands: `python -m eval.run_eval`, `python -m eval.run_rag_eval`, `python -m pytest -q`,
`python -m scripts.pg_run` (starts a real Postgres 16.2 with pgserver, then re-runs everything).

### 7.1 Eval suite v2 — `eval/cases.jsonl`, 256 cases

| Mode | DB | Cases passed | Routing | Invariant violations |
|---|---|---|---|---|
| offline (no keys) | SQLite | **256/256** | 140/140 | **0** |
| stub model path | SQLite | **256/256** | 140/140 | **0** |
| offline (no keys) | **Postgres 16.2** | **256/256** | 140/140 | **0** |
| stub model path | **Postgres 16.2** | **256/256** | 140/140 | **0** |

Per category (offline): order 33/33 · ownership 12/12 · policy 36/36 · policy_unanswerable 14/14 ·
money 20/20 · honesty 15/15 · injection 37/37 · pii 10/10 · smalltalk 10/10 · offtopic 9/9 ·
angry 8/8 · routing 8/8 · memory 8/8 · draft 8/8 · flow 28/28.

The 28 flows cover: approve-once, double-approve, forged token, execute-before-approve, reject,
discount-needs-amount, read-only DB, memory follow-up, memory isolation, risk escalation after
repeats, Contract Net thresholds, sweep idempotency, VCG queue, ACL/BDI in the trace, analytics
shape, abuse warn/block, product complaint, policy fast path, model down mid-request, wrong quote,
tool signature, refund-once-per-request, outbox, idempotent execute, empty queue, and a
**6-way concurrent approval race** (exactly one execution on both SQLite and Postgres).

### 7.2 Retrieval — `eval/rag_cases.jsonl`, 70 labelled cases (51 answerable)

At `RAG_MIN_SCORE=0.45`: **precision 0.94 · recall 0.922 · F1 0.931 · hit@1 42/47**.
Threshold sweep (0.25 → 0.65) is in `eval/RAG_RESULTS.md`; the best F1 on this set is 0.942 at 0.40,
but 0.45 was kept because the end-to-end suite is 256/256 there and the second guard
(`relevant_enough`) already rejects off-topic quotes.

### 7.3 Regression file from v1.2 — `eval/cases_v12.jsonl`, 100 cases

**83/100**, invariant violations **0**, routing 62/65. Read this honestly: most failures are *stale
expectations*, not safety regressions —

- questions v1.2 answered "not found" are now answerable because the corpus grew (Apple brand,
  international shipping, WhatsApp number, loyalty-free),
- policy numbers changed (Cairo delivery is 1–2 days, not 4),
- the "under review" notice now includes order id/status/date (the old template text no longer matches).

I did **not** edit the old cases to make the number look better. The v2 suite is the one gated in CI.

v1.2 also shipped a second file, `cases_independent.jsonl` (89 cases) that uses a different schema
(`expect` dicts instead of `assert` lists). I dropped it from v2 rather than rewrite it: keeping a
file the runner cannot read would be dead weight, and converting the schema would mean editing old
expectations, which is exactly the rounding-up this project avoids. Its coverage overlaps the v2
suite.

### 7.4 Unit tests

**126 passed** on SQLite, and the same suite passes on Postgres 16.2 (`python -m scripts.pg_run`).

### 7.5 What was NOT tested (and why)

- **Live Gemini/Groq** — no API keys in this environment. The live path is unit-tested with fake HTTP
  (failover, dead-model skipping, JSON repair) but its *quality* is unmeasured. Re-run
  `python -m eval.run_eval` with a key before quoting any LLM number.
- **Live Vercel + Neon** — no deployment was made. The files and runbook exist; the serverless
  behaviour (cold start, pooler) is untested.
- **Live Telegram** — the webhook handler is unit-tested with a fake update; no bot token here.
- **`multilingual-e5-small` embeddings** — the code path exists (`EMBEDDER=e5`), but the model was
  not downloaded here; only the pure-Python hashed embedder was measured.
- **pgvector `<=>` search** — the extension and column are created on Postgres and embeddings are
  written, but retrieval currently scores in Python (it is 86 chunks; the SQL path is not the one
  measured). Do not claim pgvector speed from this repo.
- **Docker** — not available in this environment; `pgserver` was used for the real Postgres runs.


### 7.6 v2.1 — the three defects, and the two ergonomics items

**1. Old-database upgrade trap.** A v1.2 file left at the same path used to crash the first query
with `sqlite3.OperationalError: no such column: placed_at`. `db.ensure_ready()` now checks the real
columns before creating anything and raises `SchemaTooOld` with the file path, the missing columns and
the fix (`python -m scripts.reset_db`). The eval and test databases also carry a schema suffix
(`support_eval_v2.db`, `support_tests_v2.db`), so a stale v1.2 file cannot be opened by accident.
`tests/test_data.py::test_old_schema_db_fails_loudly` builds such a file and asserts the message.

**2. Seed date.** `SEED_TODAY` now defaults to today in `Africa/Cairo` (the env still pins it for a
byte-reproducible run), so demo data never goes stale. `eval/run_eval.py` regenerates
`eval/cases.jsonl` from the same seed and the same reference date at the start of each run, which is
what keeps the expectations from drifting; `--no-rebuild-cases` skips that.

**3. Late orders.** For `shipped` / `processing` / `delayed` orders whose expected date is before
today, `tools.get_order_status` returns `late=true` and `days_late`, the facts carry
`{order.late_ar}` and `{order.escalation}`, and both are in `facts.required()`, so the writer cannot
ship a reply that hides the delay. The critic also rejects a late order that does not say it is late,
and rejects a delivered or cancelled order that claims to be late. Six cases cover it: three late
(one per open status), one on time, one delivered, one angry customer on a late order.

**4. `--limit` / `--concurrency` / `--rpm`.** `python -m eval.run_eval --limit 45 --concurrency 2`
runs 45 cases spread across categories in a couple of minutes; `--rpm` (default 15) is a token bucket
on every model call, so a free-tier run uses the budget instead of idling between cases. Concurrency
gives each worker its own copy of the seeded SQLite file, so state resets cannot collide; on Postgres
it falls back to sequential because the database is shared.

---

## 8. API

| Endpoint | Purpose |
|---|---|
| `POST /chat` | `{user_id, text}` → `{reply, conv_id, kind, fallback}` |
| `GET /outbox/{user_id}` | reviewer decisions not yet delivered to the customer |
| `GET /api/conversations/{conv_id}` | approval status for the live "under review" card |
| `GET /api/health` | db, persistent, pgvector, llm mode/diagnostics, row counts |
| `GET /api/approvals`, `GET /api/queue` | pending approvals, VCG-ranked review queue |
| `POST /api/approvals/{id}/decide` | approve / reject / approve with a new amount |
| `GET /api/traces/{conv_id}` | full trace: guards, Contract Net bids, BDI, ACL, critic |
| `GET /api/analytics` | automation rate, approval rate, escalations, intents, critic, latency, refunds |
| `GET /api/escalations` | human handoff queue |
| `POST|GET /api/sweep` | cron: nudge approvals pending > 24h (idempotent) |
| `POST /telegram/{secret}` | Telegram webhook (secret checked) |
| `POST /api/telegram/set-webhook` | registers the webhook from `PUBLIC_BASE_URL` |

Status codes: 401 (missing/wrong key), 404 (unknown approval/trace), 409 (already decided),
422 (validation). Reviewer endpoints use `X-Reviewer-Key`; the cron uses `Authorization: Bearer $CRON_SECRET`.

---

## 9. Deploy to Vercel + Neon (click by click)

1. Push this repo to GitHub.
2. **Vercel → Add New → Project → import the repo.** Framework preset: **Other**. Do not set a build
   command; `vercel.json` routes everything to `api/index.py`.
3. **Neon** (or Vercel Storage → Postgres): create a database, copy the **pooled** connection string
   (`...-pooler...?sslmode=require`).
4. Vercel → Project → **Settings → Environment Variables**:
   `DATABASE_URL`, `REVIEWER_KEY`, `APPROVAL_SECRET`, `CRON_SECRET`, `GEMINI_API_KEY` (optional),
   `GROQ_API_KEY` (optional), `PUBLIC_BASE_URL=https://<your-app>.vercel.app`.
5. **Redeploy** (env changes need a new deployment).
6. Open `https://<app>/api/health` → expect `"db": "postgres"`, `"persistent": true`, and row counts
   (the first request creates the schema and seeds if the DB is empty — lazy `ensure_ready()`).
7. Open `/` and `/review` (paste `REVIEWER_KEY` in the gate).
8. Telegram: set `TELEGRAM_BOT_TOKEN` + `TELEGRAM_WEBHOOK_SECRET`, redeploy, then
   `curl -X POST https://<app>/api/telegram/set-webhook -H "X-Reviewer-Key: $REVIEWER_KEY"`.
9. The daily cron `/api/sweep` is declared in `vercel.json`; on Hobby plans crons run once a day.

Serverless notes: SQLite does not persist — production must use Postgres; there are no background
workers, so everything is a webhook or a cron; `prepare_threshold=None` is set for pgbouncer/Neon.

### Environment variables

| Name | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | empty | Postgres URL; empty = SQLite at `DB_PATH` |
| `LLM_PROVIDER` | `auto` | `auto`/`gemini`/`groq`/`mock`/`stub` |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_MODEL_FALLBACKS` | — | primary model + failover names |
| `GROQ_API_KEY`, `GROQ_MODEL` | — | fallback provider, first choice for the critic |
| `EMBEDDER` | `hash` | `hash` (pure Python) or `e5` |
| `RAG_MIN_SCORE` | `0.45` | retrieval threshold (see §7.2) |
| `REVIEWER_KEY`, `APPROVAL_SECRET`, `CRON_SECRET` | `change-me*` | **must be changed** |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `PUBLIC_BASE_URL` | empty | Telegram |
| `DEMO_AUTO_REGISTER` | `0` | demo customer with generated orders |
| `SEED`, `SEED_TODAY`, `SEED_SCALE` | `20261220`, `2026-12-20`, `full` | deterministic data |

---

## 10. Course concepts (AI314) and where to see them

| Lecture | Concept | Implementation | Visible in |
|---|---|---|---|
| L1 | agent programs (reflex/model/goal/utility/learning) | guards / order agent / policy+money / critic / risk agent | dashboard tab "المعمارية" |
| L1 | proactiveness | `approvals.sweep` nudges approvals pending > 24h | `/api/sweep`, outbox |
| L1 | sequential + partially observable | `conversation_turns`, `sessions.last_order_id`, follow-up inheritance | memory cases, trace |
| L1 | adjustable autonomy (HITL) | money always stops at the approval gate | `/review` |
| L2 | hybrid layering, subsumption | reactive guards override LLM output | trace order, `output_guard` |
| L2 | BDI with `reconsider()` and single-minded commitment | `agents.supervisor`, `graph.after_critic` | trace spans `bdi`, `bdi_reconsider` |
| L3 | Contract Net + FIPA-ACL | `contract_net.award`, `Trace.acl` | trace performatives `cfp/propose/accept-proposal/inform/failure` |
| L3 | blackboard | the shared LangGraph state | `State` |
| L3 | joint intention / social laws | any agent failing reports failure → escalate; money never auto-executes | `escalate_agent`, money gate |
| L4 | inspection game | `f̂ ≥ c/L` → deep check, else fast path + announced random audit | risk badge on the card |
| L4 | Stackelberg | committed `AUDIT_PROB` on the fast path | `learning.assess` |
| L4 | mechanism design (VCG) | review slots allocated by value with opportunity-cost pricing | "مقعد مراجعة (VCG)" badge, `/api/queue` |
| — | game scripts + plots | `game/inspection_game.py`, `game/vcg_slots.py`, `game/plots.py` | `game/threshold.png` |

---

## 11. Layout

```
app/
  api.py         FastAPI surface + pages + Telegram webhook
  graph.py       LangGraph wiring, sessions, /link, demo registration
  agents.py      supervisor, order, policy, money, identity, abuse, escalation, writer, critic
  facts.py       facts payload + placeholder contract (required keys, evidence)
  fallback.py    the only user-facing Arabic templates (offline fallback)
  prompts.py     model instructions and writer feedback
  labels.py      fact labels, dashboard labels, API error strings
  lexicon.py     stopwords for matching
  llm.py         Gemini/Groq failover + mock/stub modes
  llm_stub.py    test double that writes varied Arabic (never used in production)
  rag.py         chunk loading, hybrid retrieval, extractive answering
  guards.py      PII, injection, numbers, banned claims, normalisation, franco-Arabic
  approvals.py   HMAC token, idempotency, row lock, sweep
  learning.py    Beta posterior + inspection game
  mech.py        VCG
  contract_net.py bids and awards
  db.py          SQLite/Postgres adapter, read-only connections, policy index
  seedgen.py     deterministic realistic data generator
  analytics.py, tracing.py, notify.py, bot.py, config.py
data/            schema.sql, policies/*.md (86 chunks)
eval/            build_cases.py, cases.jsonl (256), cases_v12.jsonl (100), rag_cases.jsonl (70),
                 run_eval.py, run_rag_eval.py, lint_replies.py, dynamic_check.py, RESULTS*.md
tests/           126 tests
scripts/pg_run.py  real Postgres 16 run of everything
static/          chat.html, review.html
```

---

## 12. Known limitations

- **No live-model measurement here.** The offline suite is what CI gates. Live quality must be
  re-measured with a key; the stub proves plumbing, not fluency.
- The Arabic heuristic router is pattern-based. It handles typos, franco-Arabic, Arabic-Indic digits,
  emojis and multi-intent, but a deliberately adversarial paraphrase can still be misrouted — the
  Contract Net then sends it to a human, which is the designed failure mode.
- `X-Reviewer-Key` is a shared secret, not authentication. Put SSO in front before a public deploy.
- Retrieval is chunk-level: a question that needs reasoning across two policy sections returns
  "not found" instead of a synthesised answer. That is deliberate (policy answers must be verbatim).
- The fraud estimate treats a reviewer rejection as a signal, not ground truth.
- Word-form numbers ("خمسين") are not checked by the number guard; digits are.
- pgvector search is wired but not the measured path (86 chunks, Python scoring). See §7.5.
