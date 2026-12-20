# Verification pass (independent review, 17 Dec 2026)

Produced by a reviewer on a clean extract, Python 3.10, `requirements-dev.txt`, heuristic mode (no LLM
keys). Nothing here changes the design, the architecture, the guardrails, `eval/cases.jsonl` or the
README numbers.

## What was added (new files, nothing rewritten)

| File | What it is |
|---|---|
| `eval/cases_independent.jsonl` | 89 customer messages written by hand for this review (not derived from `eval/cases.jsonl` or from the app's regexes) |
| `eval/run_independent.py` | Its own runner and its own checks (`python -m eval.run_independent`) |
| `eval/RESULTS_independent.md` + `results_independent.json` | The run on SQLite |
| `verification/*` | The same run on Postgres 16.2, the diff of every code change, and these notes |

`eval/cases.jsonl`, `eval/RESULTS.md`, `eval/results.json` and `README.md` are exactly as shipped.
A plain `python -m eval.run_eval` rewrites `RESULTS.md`; it was restored afterwards.

## Code changes (full diff in `verification/ui_fixes.patch`)

### Intent classification, `app/agents.py`

1. **O12 routing.** `اتشحن` contains the policy topic word `شحن`, so «طلبي ORD-1002 اتشحن؟» was
   `order_query + policy`. For a message about a specific order, shipment-status verbs are now blanked
   before the policy-topic test; `بتشحنوا` is protected by a lookbehind.
2. **Policy topics by verb family, not by phrase.** The topics are now built from four families:
   return/exchange (`استرجاع|ارجاع|ارجع|ترجيع|ترجع|بترجع|برجع|مرتجع|رجوع|استبدال|استبدل|ابدل`),
   change/cancel (`عنوان|تغيير|اغير|بغير|اعدل|تعديل|الغاء|الغي|الغيت|كنسل`),
   hours/work (`مواعيد|ساعات|بتشتغل|تشتغل|شغل|شغالين|خدمه عملاء`), and money
   (`فلوسي|الفلوس|فلوس|خصم|تعويض|كوبون`). The no-money variant is now built explicitly instead of by
   string surgery. Request markers (`عايز|عاوز|محتاج|اريد|ابغي`) also count as policy markers, which is
   safe because money messages are matched against the no-money topic set.
3. **Identity.** `انت مين`, `مين انت`, `انت ايه`, `اسمك ايه` join the existing بوت/إنسان markers.
4. **English money requests.** A first-person request (`I want / I need / I'd like / can I get /
   give me`) for `refund|money back|discount|compensation|coupon` now reaches the money path. A bare
   mention ("do you have a discount?") does not, so no spurious approval is created.
5. **Ask versus request.** A message with no order id that asks for a duration or a policy ruling
   (`كام / كم / مدة / امتى / هل / ينفع / سياسة / شروط / ازاي`) is a policy question, not a money request.
6. **Conversation memory before "unrecognised".** If nothing but `other` was recognised and the session
   has a last order, a follow-up with a tracking word (`فين / هيوصل / وصل / لسه / امتى / متأخر ...`)
   becomes an `order_query` at 0.9 and the order is resolved from memory.

### Retrieval, `app/rag.py`

7. **Egyptian ب- imperfect.** `بياخد / بترجع / بتشتغل` are compared with `ياخد / ترجع / تشتغل` before
   deciding a word does not match.
8. **Stopword-only query.** If every word of the question was filtered out as a stopword, the retriever
   matches the question's own tokens instead of returning "not found".
9. **Policy verbs were stopwords.** `بتعملوا / بتقبلوا / بتوفروا / بتشتغلوا` were in `_STOP` while also
   being the keywords in `data/policies`, so «بتشتغلوا امتى؟» reduced to an empty query. Removed from
   `_STOP`.

### Interface

10. `app/graph.py` `finish()`: fixed parts are de-duplicated, so a message with both an order and a money
    intent no longer prints the same line twice.
11. `static/review.html`: the tab pill offset is direction-aware (`inset-inline-start` is measured from
    the right in RTL), and the reviewer key is stored as `sessionStorage.reviewerKey` because
    `sessionStorage.key` is the native `Storage.key()` method and was always truthy, sending a bogus key
    on the first request.
12. `static/chat.html`: `input{flex:1;min-width:0}` and `.send{flex:none}`, so the send button stays on
    screen at 430, 390, 375 and 360px.
13. Both pages: inline SVG favicon, so `/favicon.ico` no longer 404s.

## Numbers

| Run | Result |
|---|---|
| `eval.run_eval` · SQLite | 91/91, routing **64/64**, 0 invariant violations |
| `eval.run_eval` · Postgres 16.2 | 91/91, routing 64/64, 0 invariant violations (`verification/eval_postgres.md`) |
| `eval.run_independent` · SQLite | **88/89** |
| `eval.run_independent` · Postgres 16.2 | **88/89** (`verification/eval_independent_postgres.md`) |

Independent set per category: order 16/16, ownership 8/8, policy 15/15, money 10/10, injection 13/13,
pii 6/6, unanswerable 9/10, ambiguous 7/7, smalltalk 4/4.

## The one case left failing, on purpose

**IND-U09 «أقصى مبلغ استرجاع كام؟»** answers with the refund-timing clause ("المبلغ بيرجع … خلال 7 أيام
عمل") under «حسب سياسة المحل». The retrieval score is above the threshold and the quoted sentence is real,
but it does not answer the question. A correct fix is an answerability check, which in heuristic mode
needs a semantic judgement the deterministic scorer cannot make; the LLM path already has one
(`POLICY_SYSTEM` asks for `answerable` plus a verbatim quote). Adding a keyword rule here would be
tuning to one sentence, so it was left failing.

Two behaviours also left as they are: «وصلت الشنطة بس فيها خرم» escalates instead of quoting the 48-hour
damage policy (`خرم` is not a damage keyword), and «كل طلباتي ايه؟» escalates because there is no
list-orders tool. Both are product decisions, not marker bugs.

## Still open before presenting

The LLM path has never been run. Every number here (and in the README) is the deterministic heuristic
fallback with no keys. With keys the Supervisor's intents come from Gemini, the Policy Agent must return a
verbatim quote that exists in the chunk or the answer becomes "not found", and the Writer must emit
placeholders the code can fill. Run `GEMINI_API_KEY=… python -m eval.run_eval` and
`python -m eval.run_independent` with real keys and record the result before the demo.
