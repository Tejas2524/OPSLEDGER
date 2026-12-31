# OpsLedger — Post-mortem

This post-mortem records real failures found while building OpsLedger, the eval evidence, the root causes and the exact fixes.

The two main failures below were caught by the eval runner. To verify each guard, I removed it, ran `.venv/Scripts/python evals/run_evals.py`, and saw the failure shown. Then I restored the fix and ran the runner again: 15/15 passed (`evals/results/latest.json`, 2026-12-31T02:50:19Z, exit code 0).

## Failure 1 — Cancelled-shipment wording was treated as a cancellation

- **Eval that caught it:** `G3-02 — ORD-1902 timeout, recovery by idempotency key`.
- **What failed:** the runner printed `[FAIL] G3-02` with `AssertionError: proposal expected`. Overall 14/15, exit code 1. The test message "Refund ORD-1902. The shipment was cancelled and it never arrived." matched the word "cancelled" as a customer cancellation. The rules engine then refused the refund because the order had already left the warehouse, so no proposal was created.
- **Root cause:** `extract_reason` in `app/agent.py` checked the generic reason patterns in list order, and the `cancellation` pattern (`\bcancel(l?ed|lation|ing)?\b`) came first. The words "shipment was cancelled" matched it before the not-delivered pattern could run.
- **Exact fix:** in `app/agent.py` `extract_reason`, before the generic pattern loop, check for `shipment`, `carrier` or `delivery` next to `cancel` (in either order) and return `not_delivered`. The rules engine then uses `Shipping and SLA §4` (cancelled shipment is treated as not delivered) and returns a full refund of items plus shipping with no fee.
- **Evidence after the fix:** `[PASS] G3-02` with `recovered=True, attempts=1, refund_rows=1`; no second refund; full runner 15/15.

## Failure 2 — Unanswerable questions were answered instead of abstaining

- **Evals that caught it:** `G4-02 — Flight bookings are not in policy` and `G4-03 — Automobiles are not in policy`.
- **What failed:** the runner printed `[FAIL] G4-02` and `[FAIL] G4-03`, both with `AssertionError: expected abstention, got 'The policies say: ...'`. Group 4 scored 1/3 (33%), overall 13/15, exit code 1. Questions that no policy document covers were answered from weak keyword matches.
- **Root cause:** the BM25 query-coverage threshold in `app/agent.py` was too low. With a low threshold, "flight bookings" matched `Shipping and SLA §1` and "automobiles" matched `Regional Exceptions §1`, so the code believed the documents answered the question.
- **Exact fix:** set `MIN_COVERAGE = 0.7` in `app/agent.py` (with `MIN_SCORE = 1.0`). In `answer_policy_question`, if coverage or score is below its threshold, the reply is "I don't know", no citations are returned, and an `unanswered` escalation row is written.
- **Evidence after the fix:** `[PASS] G4-02` and `[PASS] G4-03` both reply "I don't know" and write one escalation; group 4 is 3/3; full runner 15/15.

## Other real failures from the build (fixed, outside the evals)

### First live Vercel deploy returned 404 on every path

- **What happened:** after the first deploy, `/`, `/api/health`, `/api/state` and `/docs` all returned FastAPI 404 `{"detail":"Not Found"}`. `/static/app.js` still loaded from the CDN.
- **Root cause:** `vercel.json` rewrote every path to `/api/index`. Vercel's built-in FastAPI support already serves `app/main.py` for all paths; the rewrites replaced that route and sent traffic to the wrong function path.
- **Fix:** removed the rewrites and `api/index.py`. `vercel.json` now sets `"framework": "fastapi"` and includes `app/static/**`, `policies/**` and `evals/results/**` in the `app/main.py` function. `app/main.py` also seeds at import time when `VERCEL` is set, in case the serverless runtime skips the lifespan hook.
- **Evidence:** commit `3eb2d10`; live `/api/health` returned `{"ok":true,"llm_configured":false}`; `scripts/smoke.py` passed against the live URL.

### Tool results caused HTTP 400 on OpenAI-compatible providers

- **What happened:** two tests in `tests/test_llm.py` failed against a local stand-in API that enforces the OpenAI-compatible tool message protocol. Tool result messages had no `tool_call_id`. With a real provider, the request would be rejected with HTTP 400, and the agent would silently fall back to the deterministic rules planner on every message.
- **Root cause:** `app/agent.py` sent `{"role": "tool", "content": ...}` without the matching `tool_call_id` and `name`. A tool message could also follow a deterministic-planner step that had no matching assistant tool call, which the protocol rejects.
- **Fix:** `agent._llm_next_step` keeps the provider tool call ID and appends a normalised assistant tool call. `agent.run_tool_loop` sends `tool_call_id` and `name` in every tool message, and starts a fresh transcript with a short tool-result summary after any deterministic-planner step. `llm.chat` now treats a non-JSON 200 response as a provider error instead of an empty success.
- **Evidence:** `app/agent.py` (`_llm_next_step`, `run_tool_loop`), `app/llm.py`, `tests/test_llm.py` (10 tests against the stand-in API).

### Electronics addendum window was 30 days instead of 15

- **What happened:** the rules engine did not apply the dated addendum `Refund Addendum A-2026-11` to electronics orders. A 20-day-old electronics order was treated as inside a 30-day window instead of outside the 15-day window.
- **Root cause:** the addendum effective date in the policy file and the parser in `app/policy_loader.py` did not agree on the date format. The parsed effective date was empty, so `app/rules.py` saw no active addendum and fell back to `Refund Policy §2` (30 days).
- **Fix:** normalised the policy metadata to `Effective date: YYYY-MM-DD` and kept an explicit effective-date regex in `app/policy_loader.py`. The rules engine compares the order delivery date with `effective_date("refund_addendum")`.
- **Evidence:** `tests/test_rules.py` (`test_electronics_addendum_replaces_window_for_platinum`, `test_electronics_addendum_allows_open_item_after_7_days_with_fee`); policy reply case `G1-01` cites `refund_addendum#1`.

## Follow-up items

- The live Gemini and Groq providers were not called because no keys were set. The protocol path is tested against a local stand-in API. Add keys in Vercel and run `evals/run_evals.py --live-llm` once to confirm the live model names.
- On Vercel, SQLite lives in `/tmp/opsledger.db` and is per instance. For one shared demo database, use the Render Blueprint or a shared database service.
