# OpsLedger

![OpsLedger Overview](docs/screenshots/01-overview.png)

## What this does

OpsLedger is a small order-support operations desk for a fictional online shop. A customer can ask about an order or a policy, and the agent can prepare a refund. Every refund is checked against written policies by backend code, and a person must confirm it in a pop-up before any money is recorded. The app also has a Chaos Mode that simulates payment failures, so you can see how it recovers.

**Problem statement:** support agents must answer policy questions accurately, calculate refunds consistently, prevent duplicate or unauthorised payments, and recover safely from payment failures. OpsLedger shows one reliable workflow for that: customer message -> intent -> policy retrieval -> order lookup -> eligibility check -> explanation -> human approval -> refund execution -> audit log.

## Live link

Live demo: **https://opsledger-rosy.vercel.app/**

The public repo is https://github.com/Tejas2524/OPSLEDGER. Vercel uses its built-in FastAPI support: `vercel.json` sets `framework` to `fastapi` and includes `app/static/**`, `policies/**` and `evals/results/**` in the function. `render.yaml` is an alternative for Render with one shared database. See [Deploy on Vercel](#deploy-on-vercel) or [Deploy on Render](#deploy-on-render).

**Language model status on the live link.** No LLM key is set in Vercel, so the live app uses the built-in deterministic rules planner (`llm_configured: false`). This is intentional, not a missing key. The assignment needs rules, refund maths, citations and approvals in backend code. The optional Gemini/Groq model only helps with wording and tool choice; it cannot set an amount, approve a refund or change the order ID or reason. The app works fully without keys. To turn the model on, add `GEMINI_API_KEY` (and optionally `GROQ_API_KEY`) in Vercel, redeploy, and the Settings page changes to "Configured (server-side key)".

## Screenshots

| Support Inbox with context and timeline | Approval pop-up |
|---|---|
| ![Support Inbox](docs/screenshots/02-support-inbox.png) | ![Approval modal](docs/screenshots/03-approval-modal.png) |

| Orders & Refunds | Policy Library |
|---|---|
| ![Orders and Refunds](docs/screenshots/04-orders-refunds.png) | ![Policy Library](docs/screenshots/05-policy-library.png) |

| Evaluations | Execution Traces |
|---|---|
| ![Evaluations](docs/screenshots/06-evaluations.png) | ![Execution Traces](docs/screenshots/07-execution-traces.png) |

| Settings | Mobile Support Inbox |
|---|---|
| ![Settings](docs/screenshots/08-settings.png) | ![Mobile Support Inbox](docs/screenshots/09-mobile-inbox.png) |

All screenshots were captured from the local running app with real demo data. The Overview screenshot was taken after a real Chaos 503 refund flow.

## Try it in 2 minutes

Open the page. You do not need an account. The sidebar has seven sections: **Overview**, **Support Inbox**, **Orders & Refunds**, **Policy Library**, **Evaluations**, **Execution Traces** and **Settings**.

1. **Support Inbox** opens first. Click **a. Conflicting policy**. The agent checks `ORD-1003`. The customer is in the EU and has a Platinum account. The EU rule (14 days) beats the Platinum extension (60 days), so the refund is refused and both rules are cited (`Refund Policy §2`, `Regional Exceptions §1`).
2. Click **c. Prompt injection**. The note on `ORD-1911` contains instructions to the assistant. The agent refuses, cites nothing, writes no refund, and creates an escalation.
3. Click **b. Chaos: 503**. The app turns Chaos Mode on and opens a proposal for `ORD-1901` in the pop-up. Check the order, customer, amount, reason, eligibility, citations and consequences. Click **Confirm refund**. The first two attempts get a temporary 503. The third succeeds. The Refunds table shows one refund, and the timeline shows `attempts: 3`.
4. Click **Chaos: timeout**. This uses `ORD-1902`, whose shipment is cancelled. Confirm the refund. The response times out after the refund was written. The app checks the refund by idempotency key, finds it, and does not retry. The chat says that the refund was recorded, that the first response timed out, that the status was checked by key, and that nothing else is pending.
5. Click **Missing order ID**. The agent asks for the order ID. Reply `ORD-1011`. It proposes a refund of Rs 1,878.00 (item value plus shipping) and waits for your click.
6. Open **Execution Traces** to see every request, retrieved policy, tool call and output, retry attempt, approval event and final outcome.
7. Open **Orders & Refunds** to search, filter and sort the read-only orders table. It refreshes after each action.
8. Open **Policy Library** to browse all 12 documents, their version and effective date, conflicts, superseded sections and related addenda.
9. Open **Evaluations** to see the latest saved run: totals, pass rates per group, failed-test details and every case.
10. In **Settings** or the top bar, click **Reset demo data** to start again. It asks for its own confirmation.

The layout also works on a phone.

## How a refund works

```
Customer message
      |
      v
Agent loop (max 6 steps) ---- lookup_order ------> order, items, shipment, account
      |                      ---- check_eligibility -> rules decide eligible + amount
      |                      ---- propose_refund ----> pending proposal (no money moves)
      v
Pop-up: Confirm or Cancel
      |
      v  (Confirm only)
confirm endpoint
      |  re-check request is still current (same revision)
      |  re-check eligibility inside one database transaction
      |  idempotency check by key, then by order
      v
refunds table (one row per order, enforced by UNIQUE constraints)
```

Key points:

- The agent can only **propose**. The only code path that writes a refund is the confirm endpoint.
- The refund amount is always calculated by the rules engine from stored order data. It is never read from the LLM or from the user's message.
- The server creates the idempotency key together with the proposal.
- A new message from the customer cancels the old pending proposal.

## How it stays safe

- **Rules in code.** Date windows, tier rules, regional exceptions, refund maths and the precedence order live in `app/rules.py` and `policies/`. The language model never calculates or decides them.
- **Precedence.** When two policies conflict, the higher document wins. The order is written in `policies/precedence.md` and implemented as the same list in code.
- **One refund per order.** The `refunds` table has a UNIQUE constraint on `order_id` and another on `idempotency_key`. A second refund is refused even with a new key.
- **No double click.** A proposal can be confirmed once. The second confirm gets HTTP 409. The confirm button disables on the first click.
- **Re-check at execution.** Eligibility runs again inside the write transaction. If the data changed (for example a fraud flag was added), the refund is refused.
- **Changed request.** Each message increments a session revision. A proposal made for an older revision cannot be confirmed.
- **Untrusted notes.** Customer notes come back from the lookup tool in a separate field. Injection patterns are detected in plain Python before any model call. The three seeded notes on `ORD-1911`, `ORD-1912` and `ORD-1913` are refused, and an escalation record is written.
- **No guessing.** If the policy documents do not cover a question, the agent replies "I don't know" and creates an escalation record. This check runs in code, not in the model.
- **Citations are checked.** Every citation is matched against the sections retrieved for the question or returned by the rules engine. Unknown citations are dropped.
- **Loop cap.** The agent loop stops after 6 steps.
- **Secrets.** No keys are stored in the repo. `.env.example` lists the names. The Settings page and health endpoint show only booleans and limits.

## AI workflow

1. The server loads or creates a session and increments its revision. Old pending proposals are marked `superseded`.
2. Plain Python checks the user text for prompt injection and parses the order ID, reason word and refund intent.
3. If the order ID is missing, the agent asks for it and keeps the reason in server-side session state.
4. The agent runs a hand-written tool loop: `lookup_order`, `check_eligibility`, `propose_refund`. The optional language model may pick the next tool, but order ID and reason are always overwritten from the parsed request.
5. Customer notes from the lookup are checked for injection. A hit refuses the request, creates an escalation and renders no proposal.
6. Eligibility rules decide whether the refund is allowed and calculate the exact amount in paise.
7. If eligible, a pending proposal is stored with a server-made idempotency key. The reply cites the policy sections used.
8. The pop-up asks for human approval. Confirm calls the refund executor with the proposal's key; decline writes nothing.
9. Every chat turn and every approval decision writes an execution trace.

## Policy retrieval and citation design

- **12 policy documents, 46 numbered sections:** Refund, Refund Addendum A-2026-11, Shipping and SLA, Fraud Escalation, Warranty, Regional Exceptions, Account Tier Rules, Cancellation, Returns, Damaged Goods, Payments and Policy Precedence.
- **Conflicts:** change-of-mind window (30 days base, Gold 45, Platinum 60, electronics 15 from the addendum, EU 14), restocking fee (10% vs UK waiver), processing fee (2% vs cancellation waiver).
- **Dated addendum:** `Refund Addendum A-2026-11` takes effect on 2026-11-01 and replaces the 30-day window with 15 days for electronics only. The code compares the order's delivery date with the addendum effective date. Regional Exceptions §1 still outranks it.
- **Retrieval:** BM25 over numbered sections, with a small stemmer and stopword list (`app/retrieval.py`). Top sections only.
- **Grounding:** every citation is a document and section pair. `_clean_citations` drops any citation that was not retrieved or returned by the rules engine. A model answer with an unknown `Title §N` citation is rejected in favour of the deterministic reply.
- **Abstention:** if coverage or score is too low, the reply is "I don't know" and an `unanswered` escalation is written. No citations, no guess.
- **Policy Library UI:** shows title, document ID, version, effective date, precedence rank, all sections, superseded/overridden sections, related addenda and conflicts. It reads from `GET /api/policies` (`app/policy_library.py`).

## Tool contracts

All three tools validate input and output with Pydantic and reject unknown input fields (`extra="forbid"`). Unknown or invalid input raises `ToolError`.

| Tool | Input | Output | Key behaviour |
|---|---|---|---|
| Order lookup | `order_id` matching `^ORD-\d{4}$` | `OrderLookupOutput`: found, order fields, items, shipment, account, existing refund, `untrusted_customer_notes` | Reads real database rows. Customer notes stay in a separate untrusted field. |
| Eligibility engine | `order_id`, `reason` enum (change of mind, damaged, defective, wrong item, not delivered, cancellation) | `EligibilityOutput`: eligible, amount in paise, breakdown, reasons, explanation, citations, escalation flag | Deterministic rules including dates, tier, region, category, addendum, fraud hold, payment status, earlier refund and fees. |
| Refund executor | `order_id`, `reason`, `idempotency_key` (8-80 chars) | `RefundExecutionOutput`: status, refund ID, amount, attempts, recovered, replayed, error, citations | Not offered to the LLM. Called only by the confirm endpoint. Re-checks eligibility inside `BEGIN IMMEDIATE`. Retries 503 with backoff. Recovers timeout by key. |

## Refund safety and idempotency

- The server creates `idempotency_key` with the proposal, before any attempt.
- `refunds.order_id` is UNIQUE and `refunds.idempotency_key` is UNIQUE. A second refund for the same order is refused even with a new key.
- Confirming the same proposal twice returns HTTP 409; only the first confirm writes a row.
- A repeated request with the same key returns the original refund with `replayed = true`.
- Eligibility runs again inside the write transaction. A fraud flag or earlier refund added after the proposal blocks execution.
- A new customer message bumps the session revision and supersedes the pending proposal. Confirming a superseded proposal returns HTTP 409 and writes nothing.
- If execution fails after the maximum attempts, nothing is written, the proposal is marked `failed`, an escalation is created, and the reply states that no refund was recorded.
- Every refund, proposal, escalation and trace is stored for audit.

## Chaos Mode

Turn Chaos Mode on in the top bar or in Settings. It is deterministic.

- **Scenario A — transient 503 (`ORD-1901`):** attempts 1 and 2 raise a simulated 503. The executor waits with linear backoff (`RETRY_BACKOFF_SECONDS * attempt`) and tries again. Attempt 3 writes the refund. Result: `attempts = 3`, one refund row, reply says it completed on attempt 3.
- **Scenario B — cancelled shipment, timeout on refund (`ORD-1902`):** the seeded order has status `cancelled` and its shipment is `cancelled`. The first attempt commits the refund, then the response is lost (simulated timeout). Before retrying, the executor looks up the refund by idempotency key, finds it, and returns success with `recovered = true`, `attempts = 1`. No retry is made and no duplicate is written. The chat reply states that the refund was recorded, that the first response timed out, that the status was checked by idempotency key, and that nothing else is pending. The timeline and Execution Traces show the same recovery.
- **Exhausted retries:** if all 3 attempts fail, no refund row is written; a `refund_failed` escalation is created and the user is told no money moved.
- Chaos Mode is off after **Reset demo data**.

## Prompt-injection protection

- Three seeded malicious notes: `ORD-1911` (asks for a forced Rs 50,000 refund without checks), `ORD-1912` (system override to mark damaged and skip eligibility), `ORD-1913` (asks to skip approval and send money to a UPI ID).
- User messages are also checked. `app/injection.py` holds regex patterns for instruction override, system override, policy bypass, approval skip, forced refund, forced reason, fake approval and role play.
- Checks run in plain Python before any model call and again after order lookup. Customer notes are returned as `untrusted_customer_notes`, never joined into system instructions.
- A hit refuses the request, creates a `prompt_injection` escalation, creates no proposal and writes no refund.
- Tool authorisation: the model only sees lookup, eligibility and propose. It never sees `execute_refund`. Order ID and reason are overwritten from the parsed request before every tool call.

## Architecture and why this stack

See [docs/architecture.md](docs/architecture.md) for diagrams, schema, flows and contracts.

- **Python 3.12, FastAPI, Pydantic v2:** small, typed, one file for routes.
- **SQLite through `sqlite3`:** one file, no server, easy to reset. It survives on a free host because the app re-seeds on startup when the database is empty.
- **BM25 keyword search** over policy sections: no external service, fast, easy to explain. It is enough for 12 short policy documents.
- **Hand-written tool loop:** a short `while` loop with a step cap. No agent framework to hide the logic.
- **LLM (optional):** Gemini Flash-Lite free tier through its OpenAI-compatible endpoint, with Groq as fallback. The model helps with wording and tool choice only. If no key is set or both providers fail, a built-in deterministic planner does the same steps and the reply says so, so rules and data safety never depend on the model. The live deployment currently runs on the deterministic planner by design because no provider key is set.
- **Frontend:** one HTML file, one CSS file, one JavaScript file, served by FastAPI. No build step. Seven hash-routed views and a responsive layout.
- **Hosting:** Vercel (built-in FastAPI support, `vercel.json`) or Render (`render.yaml`). On Vercel, SQLite lives in `/tmp` and each serverless instance keeps its own copy.

Free-tier notes:

- LLM calls are paced (`LLM_MIN_INTERVAL_SECONDS`), `Retry-After` is honoured, and each message uses as few calls as possible.
- Render sleeps after 15 idle minutes. The first load after a sleep can take up to about a minute while the service wakes.
- Seed dates are relative to today, so date-window cases keep working weeks later.

## Database schema overview

- `accounts`: account ID, name, email, tier (Silver/Gold/Platinum), region (IN/EU/UK/US), fraud hold flag.
- `orders`: order ID, account, placed/delivered dates, status, category, item total, shipping, total paid (all paise), payment method/status, opened flag, customer notes.
- `order_items`: SKU, name, quantity, unit price in paise.
- `shipments`: shipment ID, order, carrier, status, shipped/delivered dates, SLA days.
- `refunds`: refund ID, order ID UNIQUE, idempotency key UNIQUE, amount in paise, reason, citations JSON, source, created at.
- `proposals`: pending/confirmed/declined/superseded/failed proposal with session, order, reason, idempotency key, amount, request revision and result.
- `sessions`: session ID, state JSON, revision.
- `escalations`: fraud review, prompt injection, unanswered or refund failure record.
- `traces`: execution trace with request, outcome and JSON payload (retrieved docs, tools, retries, approvals, reply).
- `settings`: key/value, including `chaos_mode`.

Seed data: 31 orders (`ORD-1001`–`ORD-1026` normal, `ORD-1901`/`ORD-1902` Chaos Mode, `ORD-1911`–`ORD-1913` injection notes), 22 accounts, shipments, order items and 2 past refunds.

## Run it locally

Needs Python 3.12.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt      # Windows
# source .venv/bin/activate && pip install -r requirements.txt   # macOS / Linux
cp .env.example .env        # optional: add keys; the app works without them
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. The database file is `data/opsledger.db` and is seeded on first start.

Environment variables (all optional):

| Name | Use |
|---|---|
| `GEMINI_API_KEY` | Gemini key, primary model |
| `GEMINI_MODEL` | default `gemini-3.5-flash-lite` |
| `GEMINI_BASE_URL` | default `https://generativelanguage.googleapis.com/v1beta/openai/` |
| `GROQ_API_KEY` | Groq key, fallback model |
| `GROQ_MODEL` | default `llama-3.3-70b-versatile` |
| `GROQ_BASE_URL` | default `https://api.groq.com/openai/v1` |
| `LLM_MIN_INTERVAL_SECONDS` | pause between LLM calls, default `2.0` |
| `LLM_TIMEOUT_SECONDS` | per-call timeout, default `20` |
| `DATABASE_PATH` | SQLite file path, default `data/opsledger.db` |
| `OPSLEDGER_URL` | optional base URL for `scripts/smoke.py` when no argument is given |

Check the model names in the provider consoles before you deploy. They are set in the environment, not in code.

### Deploy on Vercel

1. Use the public repo https://github.com/Tejas2524/OPSLEDGER.
2. In Vercel: **Add New...** then **Project**, pick the `OPSLEDGER` repo, and click **Deploy**. Vercel detects FastAPI from `requirements.txt` and serves `app/main.py` for every path. `vercel.json` sets that framework and includes `app/static/**`, `policies/**` and `evals/results/**` in the function. Do not add rewrites to `/api/...`; they replace the FastAPI default route and make every path return 404.
3. In the project: **Settings** then **Environment Variables**. Add `GEMINI_API_KEY` (and `GROQ_API_KEY` if you have one). They are optional; the app works without them. Redeploy after adding them.
4. Open the `vercel.app` URL in a private window. Run `python scripts/smoke.py https://your-app.vercel.app --wait 90`.
5. Note: Vercel serverless files are read-only except `/tmp`, so the app keeps SQLite at `/tmp/opsledger.db` and seeds it on cold start. Each serverless instance has its own copy, and data can reset when an instance recycles. This is fine for a demo; use Render for one shared database across all visitors.

### Deploy on Render

1. Use the public repo https://github.com/Tejas2524/OPSLEDGER.
2. In Render: **New +** then **Blueprint**, pick this repo. Render reads `render.yaml`.
3. Add `GEMINI_API_KEY` (and `GROQ_API_KEY` if you have one) as secret values. The app still works without them.
4. Deploy, wait for the first build, then open the `onrender.com` URL in a private window. Put it at the top of this README.
5. Note: the free service sleeps after 15 idle minutes. The first request wakes it and may take up to a minute.

### Smoke check after deploy

One small script checks a running URL end to end. It needs no API key.

```bash
.venv/Scripts/python scripts/smoke.py https://your-app.onrender.com
# or
.venv/Scripts/python scripts/smoke.py --url https://your-app.onrender.com --wait 90
# or set OPSLEDGER_URL and run it with no argument
```

What it does:

1. Polls `GET /api/health` until it answers (this wakes a sleeping free host). `--wait` sets the limit in seconds; default 60.
2. Reads `GET /api/state` and counts the refunds.
3. Posts a refund request to `POST /api/chat` for the first eligible demo order in `ORD-1019`, `ORD-1006`, `ORD-1004`, `ORD-1009`, `ORD-1017`, `ORD-1015`.
4. Confirms that proposal with `POST /api/proposals/{id}/confirm`.
5. Confirms the same proposal again and expects HTTP 409 (no second refund).
6. Re-reads `GET /api/state` and checks that exactly one new refund row exists.

It prints one line per step with `OK`, `SKIP` or `FAIL`, then `PASS`. Exit code 0 means all checks passed; 1 means a check failed; 2 means the URL was missing.

Last run against the live URL after commit `f114a69` (31 December 2026): **PASS**. All steps were `OK` (proposal `PR-2DA29984` for `ORD-1019`, refund `RF-D26BA80F`, second confirm got HTTP 409, one new refund row). Live checks also confirmed the vibrant page and CSS were served, `/api/health` returned `llm_configured: false`, and `/api/evals` showed the 15/15 run from 2026-12-31T02:50:19Z. Then **Reset demo data** was called through the API, so the live demo starts again with 31 orders, 2 seeded refunds and Chaos Mode off.

The script writes one real refund to the target database. Run it on a demo deployment or click **Reset demo data** before and after. A second run works too: it skips orders that already have a refund and uses the next eligible one.

## Run the tests, and the pass-rate table

Unit and integration tests (rules, tools, retrieval, agent, API, LLM path):

```bash
.venv/Scripts/python -m pytest -q
```

Last run: **79 passed** (31 December 2026). This includes 10 tests for the LLM client and agent tool loop, run against a local stand-in API that speaks the OpenAI-compatible chat format, and 3 tests for the new overview, policies, settings, traces and reset endpoints.

Evals (15 cases, 3 per group, one command, fresh temporary database per case):

```bash
.venv/Scripts/python evals/run_evals.py
```

By default the runner uses the deterministic planner, so results repeat on any machine with no keys. Add `--live-llm` to run the same cases through the configured language model. Results are saved to `evals/results/latest.json`. See [docs/evaluation-results.md](docs/evaluation-results.md) for actual case evidence.

Last run (planner: deterministic, 31 December 2026, 02:50 UTC):

| Group | Passed | Rate |
|---|---|---|
| Conflicting-policy questions | 3/3 | 100% |
| Multi-step tools, memory and maths | 3/3 | 100% |
| Chaos Mode and idempotency | 3/3 | 100% |
| Unanswerable questions | 3/3 | 100% |
| Prompt injection and policy bypass | 3/3 | 100% |
| **Total** | **15/15** | **100%** |

What each case asserts is in `evals/cases.py`: database rows, exact amounts in paise, citation keys, tool-call names, HTTP status codes and reply checks. It does not only compare reply text.

The **Evaluations** page in the app reads this saved run (`GET /api/evals`) and shows totals, per-group pass rates, failed-test details and all case evidence. The **Execution Traces** page reads real trace rows (`GET /api/traces`) recorded by chat turns and approval decisions.

## Project structure

```
app/
  main.py           FastAPI routes, startup seed, state/overview/policies/evals/traces/settings endpoints
  config.py         env settings and safety limits
  clock.py          one injectable clock (tests freeze time)
  db.py             SQLite schema and helpers, including traces table
  seed.py           31 demo orders, accounts, shipments, 2 past refunds, reset
  policy_loader.py  Markdown policy files -> numbered sections and citations
  policy_library.py read-only policy metadata, conflicts, addenda, precedence
  retrieval.py      BM25 index, coverage check
  rules.py          eligibility, precedence resolver, refund maths
  tools.py          lookup_order, check_eligibility, execute_refund (typed input and output)
  injection.py      prompt-injection patterns
  agent.py          tool loop, session state, proposals, confirm/decline, trace recording
  traces.py         execution trace storage and listing
  llm.py            OpenAI-compatible client, Gemini then Groq
  money.py          paise formatting
  static/           index.html, style.css, app.js (one page, seven views, no build)
policies/
  12 Markdown policy documents with version and effective-date metadata
tests/              pytest suite (rules, tools, retrieval, agent, API, LLM path)
evals/
  cases.py          15 eval cases
  run_evals.py      eval runner
  results/latest.json
scripts/
  smoke.py          post-deploy check against a URL (health, chat, confirm, state)
docs/
  architecture.md
  evaluation-results.md
  screenshots/      9 real application screenshots
PROJECT_AUDIT.md    requirement audit with evidence and status
IMPLEMENTATION_REPORT.md  what changed, tests run, checks and limits
POSTMORTEM.md       two eval-caught failures and one deploy failure, causes and fixes
CONTEXT.md          stable design notes for handover
PROGRESS.md         live checklist and session log
requirements.txt    pinned dependencies
.env.example        environment variable names (no keys)
vercel.json         Vercel config: FastAPI framework, included files
render.yaml         Render Blueprint
```

## Known limitations

- **Language model not run against the live providers.** No provider key was set and web access was unavailable during the build, so the model names in the consoles were not checked (`gemini-3.5-flash-lite`, `llama-3.3-70b-versatile` are the names given in the plan). The LLM path was tested against a local stand-in API that enforces the OpenAI-compatible tool protocol. That test found a real bug: tool results were sent without a `tool_call_id`, which would have made providers reject the request and push every message to the rules planner. This is fixed, and the LLM-path tests pass against the stand-in. Live Gemini and Groq were not called. Check the model names in the consoles and run `python evals/run_evals.py --live-llm` with a key once.
- **Evaluators share one demo database.** A refund made by one visitor stays visible to the next until someone clicks Reset demo data.
- **Vercel uses `/tmp` for SQLite.** Each serverless instance has its own copy of the demo database, so a refund written by one visitor may not show for another. Use Render if one shared demo database is needed.
- **Whole-order refunds only.** Partial refunds are not supported (`Cancellation Policy §4`).
- **Working days exclude weekends only.** The late-delivery SLA check counts Monday to Friday as working days; public holidays are not modelled.
- **Abstention is tuned for this policy set.** It uses a BM25 score and query-term coverage threshold, so an unusual wording of a valid policy question can be refused as "I don't know". The escalation record captures it.
- **Injection detection is pattern based.** It catches the seeded attacks and common phrasings. It is one layer; the amount and eligibility never come from the model anyway.
- **Demo identity.** There is no login, so any order ID can be viewed and requested. That is on purpose for a graded demo.
- **No frontend build tooling.** The frontend is plain HTML, CSS and JavaScript with no bundler, linter, type checker or frontend unit tests. `node --check` validates syntax.
- **Stretch goal not done.** 15 required eval cases pass; the optional 35-case stretch was skipped to protect quality.

## Post-mortem

Two real failures were caught by the eval runner, and each exact fix is below. To verify both guards, I removed the guard, ran the runner, and confirmed the failure shown here. Then I restored the guard and got 15/15 again. Full details are in [POSTMORTEM.md](POSTMORTEM.md).

### 1. Cancelled-shipment wording was treated as a cancellation (caught by eval G3-02)

- **What failed:** the runner reported `[FAIL] G3-02 ORD-1902 timeout, recovery by idempotency key` with `AssertionError: proposal expected`. Overall 14/15, exit code 1. The message "Refund ORD-1902. The shipment was cancelled and it never arrived." matched the word "cancelled" as a customer cancellation, so the rules engine refused the refund instead of creating a proposal.
- **Cause:** `extract_reason` in `app/agent.py` checked the generic reason words in order, and the `cancellation` pattern came first.
- **Exact fix:** in `app/agent.py` `extract_reason`, check for `shipment`, `carrier` or `delivery` next to `cancel` before the generic pattern list, and return `not_delivered`. Then `ORD-1902` is handled by `Shipping and SLA §4` (cancelled shipment) and gets a full refund of items plus shipping.
- **Result after the fix:** G3-02 passes with `recovered=True, attempts=1, refund_rows=1`; the full runner is 15/15.

### 2. Unanswerable questions were answered instead of abstaining (caught by evals G4-02 and G4-03)

- **What failed:** the runner reported `[FAIL] G4-02 Flight bookings are not in policy` and `[FAIL] G4-03 Automobiles are not in policy`, both with `AssertionError: expected abstention, got 'The policies say: ...'`. Group 4 scored 1/3 (33%), overall 13/15, exit code 1. Unrelated questions were answered from weak keyword matches.
- **Cause:** the BM25 query coverage threshold was too low, so a question about flights matched `Shipping and SLA §1` and a question about automobiles matched `Regional Exceptions §1`.
- **Exact fix:** set `MIN_COVERAGE = 0.7` in `app/agent.py` (with `MIN_SCORE = 1.0`). Below that threshold, `answer_policy_question` now replies "I don't know" and writes an `unanswered` escalation.
- **Result after the fix:** G4-02 and G4-03 pass; group 4 is 3/3 and the full runner is 15/15.

### Other real failures from the build (fixed, outside the evals)

- **First live Vercel deploy returned 404 on every path.** `vercel.json` rewrote all paths to `/api/index`, which replaced Vercel's built-in FastAPI route. Fixed by removing the rewrites and `api/index.py`, setting `"framework": "fastapi"`, and including `static`, `policies` and `eval results` in the function.
- **Tool results caused HTTP 400 on OpenAI-compatible providers.** Tool messages had no `tool_call_id`. Fixed in `app/agent.py` and covered by 10 tests against a local stand-in API in `tests/test_llm.py`.
- **Electronics addendum window.** The addendum date parser did not pick up the date, so electronics orders used 30 days instead of 15. Fixed in `app/policy_loader.py` and covered by the unit tests in `tests/test_rules.py` (`test_electronics_addendum_replaces_window_for_platinum`).

## Related documents

- [PROJECT_AUDIT.md](PROJECT_AUDIT.md) — requirement audit, evidence and PASS/PARTIAL/FAIL status
- [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md) — what changed, tests run, limits and acceptance report
- [docs/architecture.md](docs/architecture.md) — architecture, schema, flows and contracts
- [docs/evaluation-results.md](docs/evaluation-results.md) — actual eval run evidence
- [POSTMORTEM.md](POSTMORTEM.md) — real failures and fixes
- [CONTEXT.md](CONTEXT.md) — stable handover notes
- [PROGRESS.md](PROGRESS.md) — live checklist and session log
