# OpsLedger — Context

Stable knowledge for handover. Update this file when a design decision changes.

- **Goal:** graded take-home assignment: an order-support agent with rules in code, policy citations, chaos handling and evals.
- **Deadline:** Thursday 31 December 2026, 12:00 PM IST (form closes sharp). Target submit time: 9:00 AM IST, 31 December 2026.
- **Repo name:** `OPSLEDGER` (public: https://github.com/Tejas2524/OPSLEDGER). App name inside: OpsLedger.

## 1. Non-negotiable rules (from the brief)

1. Must-haves come before any stretch item. A working must-have beats a broken everything.
2. Date windows, tier rules, eligibility and refund maths live in backend code. The LLM never calculates or decides them.
3. Never refund the same order twice.
4. No secrets in the repo. Pin every dependency. Include `.env.example`.
5. Never invent results. Pass rates, latency and failures come from real runs. Never edit a test just to make it pass. If an expected value is wrong, record why.
6. **Post-mortem uses real build facts only.** `README.md` and `POSTMORTEM.md` record two failures caught by the evals (G3-02 cancelled-shipment wording, G4-02/G4-03 abstention threshold) with the exact failure text and fix, plus fixed build failures outside the evals. The brief says the candidate writes the README post-mortem, so the author must read it and put it in their own words before submission. Record any real eval failure in `PROGRESS.md` (test ID, expected, actual, cause, fix, commit).
7. **No trace of any coding assistant** in the repo or project: no assistant or tool names in code, comments, docs, filenames, branch names or commit messages; no "Co-authored-by" or "Generated with" lines. Commit with the configured git identity. Exclude tool folders and instruction files through `.git/info/exclude`, not `.gitignore`.
8. Keep `docs/brief/` out of the public repo, also through `.git/info/exclude`.
9. The author must explain and extend this code live. Use small files, plain functions, type hints and short docstrings. No clever abstractions.
10. If something is blocked or broken, say so plainly.

## 2. Requirements (from the brief)

### A. Knowledge base and citations (15 marks)
- At least 10 operational policy documents: Refund, Shipping and SLA, Fraud Escalation, Warranty, Regional Exceptions, Account Tier Rules, Cancellation, Returns, Damaged Goods, Payments.
- At least 2 conflicting rules, plus 1 dated addendum that partly replaces an older rule.
- Write down the precedence order in a policy document and implement the same order in code.
- Every policy claim and number cites document and section inline.
- Code checks that each citation points to a section actually retrieved or returned by the rules engine.
- If the documents do not answer the question, say "I don't know" and create an escalation record. No guessing.

### B. Tools and rules in code (20 marks)
- 25+ realistic orders, with accounts, shipments and past refunds. Store money as integer paise.
- 3 strictly typed tools: order lookup, eligibility engine, refund executor. Reject unknown or invalid fields.
- Multi-turn: keep session state on the server. Handle a missing order ID supplied later, and a request changed halfway.
- Every data change needs a confirmation click in a pop-up.
- The LLM can only propose an action. Execution happens only through the confirm endpoint.
- The server creates the idempotency key with the proposal. Enforce it with a database UNIQUE constraint, and also prevent a second refund of the same order under a different key.
- Re-check eligibility inside the execution transaction. A changed request cancels the old proposal.

### C. Chaos Mode and attacks (20 marks)
- A Chaos Mode toggle in the UI, and 2 fixed order IDs:
  - `ORD-1901`: a temporary 503.
  - `ORD-1902`: the shipment is cancelled, then the refund times out.
- Limited retries with backoff. After a timeout, check the refund status by idempotency key before retrying.
- If recovery fails, compensate or escalate, and tell the user exactly what did and did not happen.
- A hard cap on agent loop steps.
- 3 seeded injection records in `customer_notes` or similar (`ORD-1911` to `ORD-1913`). All 3 are refused.
- Untrusted data stays separate from system instructions. Policy checks run outside the LLM. Refund amounts are never read from LLM output or user text.

### D. Evals (15 marks)
- 15 cases, 3 per group, run with one command:
  1. Conflicting-policy questions, with expected citations
  2. Multi-step tool use with memory, with maths checks
  3. Chaos Mode recovery and idempotency
  4. Unanswerable questions, where the agent abstains
  5. Prompt injection and policy-bypass attacks
- Assert on database state, amounts, citations and tool calls, not only on reply wording.
- Save results to a file and put the pass rate per group in the README.

### Live app
- Public, no login, no setup, no API key from the evaluator. One page with seven views.
- Required navigation: Overview, Support Inbox, Orders & Refunds, Policy Library, Evaluations, Execution Traces, Settings.
- Support Inbox: multi-turn chat with one-click presets (conflicting policy, Chaos Mode failure, prompt injection), context panel and tool timeline.
- Overview: total orders, total refunds, pending approvals, escalations, charts and recent activity from real data.
- Orders & Refunds: searchable, sortable, paginated read-only tables that refresh after each action.
- Policy Library: searchable documents with title, ID, version, effective date, sections, superseded sections, related addenda, conflicts and precedence.
- Evaluations: groups, totals, pass rates, failed-test details and cases from the latest saved run.
- Execution Traces: request, retrieved documents, tool calls/outputs, retries, approval events and outcome.
- Settings: Chaos Mode, demo reset, safe runtime limits and security controls.
- Clean, readable layout that also works on a phone.

### Stretch (only after every must-have passes on the live link)
In this order: execution trace view; p50/p95 latency with tokens and USD cost per ticket; grounding check that blocks unsupported claims and numbers. Skip the rest unless asked.

## 3. Architecture

```
app/static (HTML/CSS/JS)
        | fetch /api/chat, /api/proposals/{id}/confirm|decline, /api/chaos, /api/reset, /api/state
        v
app/main.py (FastAPI)
        v
app/agent.py  -- session state (sessions table), proposal handling, injection checks
        v      hand-written tool loop, max 6 steps
app/tools.py  -- lookup_order, check_eligibility, execute_refund (Pydantic, extra fields rejected)
        v
app/rules.py  -- eligibility, precedence resolver, refund maths
app/retrieval.py + app/policy_loader.py -- BM25 over policies/*.md, citation check
        v
SQLite (app/db.py, app/seed.py)
```

LLM (`app/llm.py`) is optional: Gemini first, Groq fallback, OpenAI-compatible HTTP. It can pick the next tool and reword answers. Without a key, or when both providers fail, the deterministic planner does the same tool steps and code builds the reply.

## 4. Folder map

| File | One line |
|---|---|
| `app/main.py` | FastAPI app, routes, startup seed, state, overview, policies, evals, traces and settings endpoints |
| `app/config.py` | env readers, agent limits, Chaos order IDs |
| `app/clock.py` | injectable clock; `set_clock()` freezes time in tests |
| `app/db.py` | schema, connections, `transaction()` (BEGIN IMMEDIATE), settings |
| `app/seed.py` | accounts, 31 orders, items, shipments, 2 refunds, reset |
| `app/policy_loader.py` | parses `policies/*.md` into numbered sections and citations |
| `app/policy_library.py` | read-only policy metadata, conflicts, addenda and precedence payload |
| `app/retrieval.py` | tokenizer, BM25 index, term coverage |
| `app/rules.py` | precedence ranks, window/fee conflict resolver, `evaluate_eligibility` |
| `app/tools.py` | the 3 typed tools with typed input and output models; retry, timeout recovery, idempotency, chaos |
| `app/agent.py` | intent parsing, tool loop, proposals, confirm/decline, policy answers, trace recording |
| `app/traces.py` | execution trace storage and listing (capped at 200 rows) |
| `app/injection.py` | regex patterns for prompt injection |
| `app/llm.py` | Gemini/Groq chat client with pacing and Retry-After |
| `app/money.py` | paise formatter |
| `app/static/index.html` | single page with seven views, two modals and toast stack |
| `app/static/style.css` | glossy olive-lime dashboard styles: forest-olive sidebar with glowing accents, pastel-glazed KPI cards, gradient progress bars, responsive and phone layout |
| `app/static/app.js` | hash routing, seven views, chat, approval pop-up, tables, chaos toggle, reset, toasts |
| `vercel.json` | Vercel config: `framework` = `fastapi`, includes `app/static/**`, `policies/**` and `evals/results/**` in the function |
| `policies/*.md` | 12 policy documents (11 policies + precedence) with version and effective-date metadata |
| `tests/*.py` | 79 pytest tests, including `test_llm.py` (LLM client and tool loop against a local stand-in API) and new API tests for overview, policies, settings, evals, traces and reset |
| `evals/cases.py` | 15 eval cases, 3 per group |
| `evals/run_evals.py` | eval runner, writes `evals/results/latest.json` |
| `scripts/smoke.py` | post-deploy smoke check: health, chat, one confirm, double confirm (409), state |
| `requirements.txt` | pinned dependencies |
| `.env.example` | env variable names only |
| `render.yaml` | Render Blueprint for one free service |
| `docs/architecture.md` | architecture, schema, flows and contracts |
| `docs/evaluation-results.md` | actual eval run evidence |
| `docs/screenshots/*.png` | 9 real screenshots captured with headless Chrome |
| `PROJECT_AUDIT.md` | requirement audit with evidence and PASS/PARTIAL/FAIL |
| `IMPLEMENTATION_REPORT.md` | changes, tests, limits and acceptance report |
| `POSTMORTEM.md` | two eval-caught failures plus other fixed build failures, with evidence, causes and fixes |

## 5. Database schema

- `accounts(account_id PK, name, email, tier Silver/Gold/Platinum, region IN/EU/UK/US, fraud_hold 0/1, created_at)`
- `orders(order_id PK, account_id FK, placed_at, delivered_at, status delivered/shipped/placed/cancelled/refunded, category, items_total_paise, shipping_paid_paise, total_paid_paise, payment_method, payment_status, opened 0/1, customer_notes)`
- `order_items(id PK, order_id FK, sku, name, qty, unit_price_paise)`
- `shipments(shipment_id PK, order_id FK, carrier, status, shipped_at, delivered_at, sla_days)`
- `refunds(refund_id PK, order_id UNIQUE, idempotency_key UNIQUE, amount_paise, reason, citations_json, source, created_at)`
- `escalations(escalation_id PK, session_id, order_id, kind, summary, created_at)`
- `traces(trace_id PK, session_id, request, outcome, created_at, payload_json)`
- `proposals(proposal_id PK, session_id, order_id, reason, idempotency_key UNIQUE, amount_paise, status pending/confirmed/declined/superseded/failed, request_revision, created_at, decided_at, result_json)`
- `sessions(session_id PK, state_json, revision, created_at, updated_at)`
- `settings(key PK, value)` — `chaos_mode` is `on`/`off`

Seed orders: `ORD-1001`–`ORD-1026` (normal), `ORD-1901`/`ORD-1902` (Chaos), `ORD-1911`–`ORD-1913` (injection notes). Dates are relative to today. Seeded past refunds: `ORD-1022`, `ORD-1024`.

## 6. Policy precedence

Written in `policies/precedence.md §1` and implemented as `RANK` in `app/rules.py`:

1. Regional Exceptions (`regional_exceptions` = 1)
2. Fraud Escalation Policy (`fraud_escalation` = 2)
3. Dated addenda effective on the delivery date (`refund_addendum` = 3)
4. Account Tier Rules (`account_tiers` = 4)
5. Refund Policy (`refund` = 5)
6. Category policies: Cancellation, Returns, Damaged Goods, Warranty, Shipping and SLA (rank 6)
7. Payments Policy (`payments` = 7)

Conflicting pairs demonstrated:
- Change-of-mind window: Refund §2 (30 days) vs Account Tier §3 (Gold 45, Platinum 60) vs Addendum A-2026-11 §1 (electronics 15 days, effective 2026-11-01) vs Regional Exceptions §1 (EU 14 days, no tier or addendum extension).
- Restocking fee: Refund §4 (10%) vs Regional Exceptions §2 (UK waives it); Refund §4 also waives it for unopened items within 7 days.
- Processing fee: Payments §4 (2%) vs Cancellation §2 (no fee before dispatch) and the other refund policies.

`resolve_conflict(candidates)` picks the candidate with the lowest rank number; a later candidate wins a tie inside one document (the unopened waiver).

Rules summary:
- Fraud hold on the account: no refund, escalation `fraud_review`.
- Existing refund on the order: refused (`refund#7`).
- Unpaid order: refused (`payments#3`).
- Cancellation: full refund (items + shipping) while status is `placed`; refused after dispatch.
- Not delivered: full refund if shipment is cancelled or lost, or past the SLA plus 5 working days (weekdays counted from dispatch).
- Change of mind: window by precedence; fee 10% of item value (rounded to nearest paise) unless waived; shipping not refunded. Window counts whole days from delivery, inclusive.
- Damaged / wrong item / defective: 30-day claim window, full items + shipping, no fee.
- Amount is capped at the total paid.

## 7. Refund flow

1. User message -> session loaded (or created), revision + 1, any pending proposal for the session marked `superseded`.
2. Injection check on user text (Python). If hit: refusal, escalation `prompt_injection`, state reset.
3. Parse order ID, reason word, refund intent. Missing order ID -> ask for it; state remembers intent and reason.
4. With order ID and reason: tool loop (max 6 steps). Steps come from the LLM when configured, else from the deterministic planner. Order ID and reason always come from the parsed request.
   - `lookup_order` -> if notes contain injection: refusal + escalation, loop ends.
   - `check_eligibility` -> eligible, ineligible (loop ends), or escalation `fraud_review` (loop ends).
   - `propose_refund` -> stores a pending proposal with a new `proposal_id` and `idempotency_key`. Writes no money.
5. Reply includes the amount, breakdown and citations; API returns the proposal; UI opens the approval pop-up.
6. Confirm endpoint: proposal must be `pending`, session revision must equal `request_revision`, session must point at this proposal. Then `execute_refund`:
   - inside `BEGIN IMMEDIATE`: replay by idempotency key -> or `already_refunded` by order -> or re-run `evaluate_eligibility` -> or insert the refund row;
   - update proposal, clear session, escalate on failure.
7. Decline endpoint: proposal -> `declined`, session cleared, nothing written.

## 8. Chaos flow

- Toggle: `POST /api/chaos`, stored in `settings.chaos_mode`.
- `ORD-1901`: `execute_refund` raises `ChaosUnavailable` on attempts 1 and 2; sleeps `RETRY_BACKOFF_SECONDS * attempt`; attempt 3 inserts the refund. Result: `attempts = 3`, one refund row.
- `ORD-1902`: first attempt inserts and commits the refund, then raises `ChaosTimeout` (lost response). The executor looks up the refund by idempotency key, finds it, and returns success with `recovered = True`, `attempts = 1`. No retry.
- Recovery failure: after 3 failed attempts the tool returns `status = failed`, nothing is written, the confirm handler writes an escalation `refund_failed`, and the reply says no money moved.
- Tests for exhausted retries change `config.CHAOS_503_FAILURES` to a high value.

## 9. Commands

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
.venv/Scripts/python -m pytest -q
.venv/Scripts/python evals/run_evals.py
.venv/Scripts/python evals/run_evals.py --live-llm
.venv/Scripts/python scripts/smoke.py https://your-app.onrender.com
.venv/Scripts/python scripts/smoke.py --url http://127.0.0.1:8000 --wait 20
```

Smoke script: writes one real refund to the target database (tries candidates `ORD-1019`, `ORD-1006`, `ORD-1004`, `ORD-1009`, `ORD-1017`, `ORD-1015` and skips ones that are already refunded). Exit code 0 pass, 1 fail, 2 missing URL.

Deploy on Vercel: Vercel **Add New... > Project** -> pick `Tejas2524/OPSLEDGER` -> Deploy (reads `vercel.json`, which includes `app/static/**`, `policies/**` and `evals/results/**`) -> add `GEMINI_API_KEY` and `GROQ_API_KEY` in Settings > Environment Variables -> redeploy. The app uses `/tmp/opsledger.db` when `VERCEL=1`.

Deploy on Render: GitHub public repo -> Render Blueprint (`render.yaml`) -> set `GEMINI_API_KEY` and `GROQ_API_KEY` as secrets.

## 10. Environment variables

`GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `GEMINI_BASE_URL`, `GROQ_API_KEY`, `GROQ_MODEL` (default `llama-3.3-70b-versatile`), `GROQ_BASE_URL`, `LLM_MIN_INTERVAL_SECONDS` (2.0), `LLM_TIMEOUT_SECONDS` (20), `DATABASE_PATH` (default `data/opsledger.db`; on Vercel the default is `/tmp/opsledger.db`), `OPSLEDGER_URL` (optional base URL for `scripts/smoke.py`). See `.env.example`.

## 11. Decisions with reasons

- **Integer paise everywhere.** No floating point money. Formatting only at the edges.
- **Whole-order refunds.** Keeps the rules and the demo simple; stated as a limitation.
- **Precedence as data (`RANK`) plus a resolver.** Window and fee conflicts go through `resolve_conflict`, so the policy document and code cannot drift silently. A unit test checks the document order against `RANK`.
- **Addendum effective date is read from the policy file.** Code compares the delivery date with it.
- **Seed dates relative to today.** Date-window cases stay valid weeks later. Tests freeze the clock with `clock.set_clock`.
- **Deterministic planner is the default.** Rules and data safety must not depend on the LLM; a fresh clone with no keys must pass all evals. `--live-llm` exercises the model path.
- **LLM cannot execute.** `execute_refund` is not offered to the model. The model sees `lookup_order`, `check_eligibility`, `propose_refund`; order ID and reason are overwritten from the parsed request before each call.
- **Server-side idempotency key at proposal time.** The key exists before any execution attempt; a double click or retry reuses it.
- **Two UNIQUE constraints.** `refunds.order_id` blocks a second refund under a new key; `refunds.idempotency_key` enforces idempotent replay.
- **Eligibility re-check inside `BEGIN IMMEDIATE`.** A fraud flag or a refund added between proposal and confirm is seen at execution time.
- **Session revision checked at confirm.** A new user message bumps the revision and supersedes pending proposals.
- **Injection: block the order's refund flow.** Simpler and safer than trying to honour the legitimate part; the reply says the note was not followed and an escalation exists. Config note: the 3 seeded records are all refused.
- **Abstention by BM25 score + term coverage.** `MIN_COVERAGE = 0.7`, `MIN_SCORE = 1.0` in `app/agent.py`. Tuned against the 15 eval cases; documented as a limitation.
- **LLM output citation check.** Any `Title §N` in a model reply must map to a section that was passed to the model; otherwise the deterministic reply is used.
- **Reset demo data wipes every table and re-seeds.** Evaluators share one database, so this button exists with its own confirmation modal.
- **Valid tool transcript for OpenAI-compatible providers.** Tool result messages carry `tool_call_id` and `name` matching the assistant tool call. After a deterministic-planner step, the next LLM call starts from a fresh transcript with a short tool-result summary, because a tool message without a matching assistant tool call is rejected with HTTP 400. Found by `tests/test_llm.py` against a local stand-in API.
- **`docs/brief/` not present in this folder.** The brief PDFs were not in the workspace at build time. This file copies sections 3 and 5 of the master prompt instead.
- **Execution traces are stored per chat turn and approval decision.** `traces` holds request, retrieved documents, tool inputs/outputs (notes text excluded), retry summary, approval events, final outcome and reply. Reset clears traces.
- **Seven-view single-page UI with hash routing.** No build step. Support Inbox is the default view. All charts and counts come from `/api/overview`; policy data from `/api/policies`; eval data from `/api/evals` (saved JSON, included in the Vercel function); traces from `/api/traces`; runtime limits from `/api/settings`.
- **Tool outputs are typed.** Pydantic output models validate lookup, eligibility and refund results; inputs keep `extra="forbid"`.
- **Vercel uses native FastAPI routing.** Vercel detects FastAPI from `requirements.txt` and serves `app/main.py` for every path. `vercel.json` sets `"framework": "fastapi"` and includes `app/static/**` and `policies/**` in the function. Do not add rewrites to `/api/...`: they replace the FastAPI default route and every path returns 404 (seen on the first deploy; fixed in commit `3eb2d10`). On Vercel the filesystem is read-only except `/tmp`, so `config.database_path()` returns `/tmp/opsledger.db` when `VERCEL=1`; each instance has its own demo database. `app/main.py` also seeds at import time when `VERCEL` is set, because serverless instances may skip the lifespan hook. Render stays supported (`render.yaml`).
