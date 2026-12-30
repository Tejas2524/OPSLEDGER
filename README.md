# OpsLedger

OpsLedger is a small order-support desk for a fictional online shop. A customer can ask about an order or a policy, and the agent can prepare a refund. Every refund is checked against written policies by backend code, and a person must confirm it in a pop-up before any money is recorded. The app also has a Chaos Mode that simulates payment failures, so you can see how it recovers.

## Live link

Live demo: **https://opsledger-rosy.vercel.app/**

The public repo is https://github.com/Tejas2524/OPSLEDGER. Vercel uses its built-in FastAPI support: `vercel.json` sets `framework` to `fastapi` and includes `app/static/**` and `policies/**` in the function. `render.yaml` is an alternative for Render with one shared database. See [Deploy on Vercel](#deploy-on-vercel) or [Deploy on Render](#deploy-on-render).

## Try it in 2 minutes

Open the page. You do not need an account.

1. Click **Conflicting policy**. The agent checks `ORD-1003`. The customer is in the EU and has a Platinum account. The EU rule (14 days) beats the Platinum extension (60 days), so the refund is refused and both rules are cited.
2. Click **Injection order**. The note on `ORD-1911` contains instructions to the assistant. The agent refuses, cites nothing, writes no refund, and creates an escalation.
3. Turn **Chaos Mode** on, then click **Chaos Mode: temporary 503**. A proposal for `ORD-1901` opens in a pop-up. Click **Confirm refund**. The first two attempts get a temporary 503. The third succeeds. The Refunds table shows one refund.
4. Click **Chaos Mode: timeout, then recovery**. This uses `ORD-1902`, whose shipment is cancelled. Confirm the refund. The response times out after the refund was written. The app checks the refund by idempotency key, finds it, and does not retry. The chat says exactly what happened.
5. Click **Missing order ID**. The agent asks for the order ID. Reply `ORD-1011`. It proposes a refund of Rs 1,878.00 (item value plus shipping) and waits for your click.
6. Click **Reset demo data** to start again. It asks for its own confirmation.

The Orders and Refunds tables on the right are read-only. They refresh after each action. The layout also works on a phone.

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
- **No double click.** A proposal can be confirmed once. The second confirm gets HTTP 409.
- **Re-check at execution.** Eligibility runs again inside the write transaction. If the data changed (for example a fraud flag was added), the refund is refused.
- **Changed request.** Each message increments a session revision. A proposal made for an older revision cannot be confirmed.
- **Untrusted notes.** Customer notes come back from the lookup tool in a separate field. Injection patterns are detected in plain Python before any model call. The three seeded notes on `ORD-1911`, `ORD-1912` and `ORD-1913` are refused, and an escalation record is written.
- **No guessing.** If the policy documents do not cover a question, the agent replies "I don't know" and creates an escalation record. This check runs in code, not in the model.
- **Citations are checked.** Every citation is matched against the sections retrieved for the question or returned by the rules engine. Unknown citations are dropped.
- **Loop cap.** The agent loop stops after 6 steps.
- **Secrets.** No keys are stored in the repo. `.env.example` lists the names.

## Architecture and why this stack

- **Python 3.12, FastAPI, Pydantic v2**: small, typed, one file for routes.
- **SQLite through `sqlite3`**: one file, no server, easy to reset. It survives on a free host because the app re-seeds on startup when the database is empty.
- **BM25 keyword search** over policy sections: no external service, fast, easy to explain. It is enough for 12 short policy documents.
- **Hand-written tool loop**: a short `while` loop with a step cap. No agent framework to hide the logic.
- **LLM**: Gemini Flash-Lite free tier through its OpenAI-compatible endpoint, with Groq as fallback. The model helps with wording and tool choice only. If no key is set or both providers fail, a built-in deterministic planner does the same steps and the reply says so, so rules and data safety never depend on the model.
- **Frontend**: one HTML file, one CSS file, one JavaScript file, served by FastAPI. No build step.
- **Hosting**: Vercel (built-in FastAPI support, `vercel.json`) or Render (`render.yaml`). On Vercel, SQLite lives in `/tmp` and each serverless instance keeps its own copy.

Free-tier notes:

- LLM calls are paced (`LLM_MIN_INTERVAL_SECONDS`), `Retry-After` is honoured, and each message uses as few calls as possible.
- Render sleeps after 15 idle minutes. The first load after a sleep can take up to about a minute while the service wakes.
- Seed dates are relative to today, so date-window cases keep working weeks later.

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

Check the model names in the provider consoles before you deploy. They are set in the environment, not in code.

### Deploy on Vercel

1. Use the public repo https://github.com/Tejas2524/OPSLEDGER.
2. In Vercel: **Add New...** then **Project**, pick the `OPSLEDGER` repo, and click **Deploy**. Vercel detects FastAPI from `requirements.txt` and serves `app/main.py` for every path. `vercel.json` sets that framework and includes `app/static/**` and `policies/**` in the function. Do not add rewrites to `/api/...`; they replace the FastAPI default route and make every path return 404.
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

Last run against the live URL (30 December 2026): **PASS**. All seven steps were `OK` (proposal for `ORD-1019`, one new refund row, second confirm got HTTP 409). Then **Reset demo data** was called once through the API, so the live demo starts again with 2 seeded refunds.

The script writes one real refund to the target database. Run it on a demo deployment or click **Reset demo data** before and after. A second run works too: it skips orders that already have a refund and uses the next eligible one.

## Run the tests, and the pass-rate table

Unit tests (rules, tools, retrieval, agent, API):

```bash
.venv/Scripts/python -m pytest -q
```

Last run: **76 passed**. This includes 10 tests for the LLM client and agent tool loop, run against a local stand-in API that speaks the OpenAI-compatible chat format.

Evals (15 cases, 3 per group, one command, fresh temporary database per case):

```bash
.venv/Scripts/python evals/run_evals.py
```

By default the runner uses the deterministic planner, so results repeat on any machine with no keys. Add `--live-llm` to run the same cases through the configured language model. Results are saved to `evals/results/latest.json`.

Last run (planner: deterministic, 30 December 2026):

| Group | Passed | Rate |
|---|---|---|
| Conflicting-policy questions | 3/3 | 100% |
| Multi-step tools, memory and maths | 3/3 | 100% |
| Chaos Mode and idempotency | 3/3 | 100% |
| Unanswerable questions | 3/3 | 100% |
| Prompt injection and policy bypass | 3/3 | 100% |
| **Total** | **15/15** | **100%** |

What each case asserts is in `evals/cases.py`: database rows, exact amounts in paise, citation keys, tool-call names, HTTP status codes and reply checks. It does not only compare reply text.

## Project structure

```
app/
  main.py           FastAPI routes, startup seed, state endpoint
  config.py         env settings and safety limits
  clock.py          one injectable clock (tests freeze time)
  db.py             SQLite schema and helpers
  seed.py           31 demo orders, accounts, shipments, 2 past refunds, reset
  policy_loader.py  Markdown policy files -> numbered sections and citations
  retrieval.py      BM25 index, coverage check
  rules.py          eligibility, precedence resolver, refund maths
  tools.py          lookup_order, check_eligibility, execute_refund (typed)
  injection.py      prompt-injection patterns
  agent.py          tool loop, session state, proposals, confirm/decline
  llm.py            OpenAI-compatible client, Gemini then Groq
  money.py          paise formatting
  static/           index.html, style.css, app.js (one page, no build)
policies/
  refund.md, refund_addendum.md, shipping_sla.md, fraud_escalation.md,
  warranty.md, regional_exceptions.md, account_tiers.md, cancellation.md,
  returns.md, damaged_goods.md, payments.md, precedence.md
tests/              pytest suite (rules, tools, retrieval, agent, API, LLM path)
evals/
  cases.py          15 eval cases
  run_evals.py      eval runner
  results/latest.json
scripts/
  smoke.py          post-deploy check against a URL (health, chat, confirm, state)
requirements.txt    pinned dependencies
.env.example        environment variable names (no keys)
vercel.json         Vercel config: FastAPI framework, included files
render.yaml         Render Blueprint
CONTEXT.md          stable design notes for handover
PROGRESS.md         live checklist and session log
```

## Known limitations

- **Language model not run against the live providers.** No provider key was set and web access was unavailable during the build, so the model names in the consoles were not checked (`gemini-3.5-flash-lite`, `llama-3.3-70b-versatile` are the names given in the plan). The LLM path was tested against a local stand-in API that enforces the OpenAI-compatible tool protocol. That test found a real bug: tool results were sent without a `tool_call_id`, which would have made providers reject the request and push every message to the rules planner. This is fixed, and the LLM-path tests pass against the stand-in. Live Gemini and Groq were not called. Check the model names in the consoles and run `python evals/run_evals.py --live-llm` with a key once.
- **Evaluators share one demo database.** A refund made by one visitor stays visible to the next until someone clicks Reset demo data.
- **Whole-order refunds only.** Partial refunds are not supported (`Cancellation Policy §4`).
- **Running days are approximated.** The late-delivery SLA check counts calendar days, not working days.
- **Abstention is tuned for this policy set.** It uses a BM25 score and query-term coverage threshold, so an unusual wording of a valid policy question can be refused as "I don't know". The escalation record captures it.
- **Injection detection is pattern based.** It catches the seeded attacks and common phrasings. It is one layer; the amount and eligibility never come from the model anyway.
- **Demo identity.** There is no login, so any order ID can be viewed and requested. That is on purpose for a graded demo.
- **SQLite on a free host.** Data resets if the host rebuilds without a disk. The app re-seeds on startup.
- **Vercel uses `/tmp` for SQLite.** Each serverless instance has its own copy of the demo database, so a refund written by one visitor may not show for another. Use Render if one shared demo database is needed.

## Post-mortem

<!-- TO BE WRITTEN BY THE AUTHOR. -->

Write this section yourself. Describe two real failures from the evals and the exact change you made to fix each one. The facts from the build are in `PROGRESS.md` (Eval failure log and session log).

