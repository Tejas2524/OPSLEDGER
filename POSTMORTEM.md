# OpsLedger — Post-mortem

This post-mortem records real failures found while building OpsLedger, their root causes and the fixes applied.
None of the 15 eval cases failed in any recorded run. The failures below were found during build checks and live deployment checks, before or outside the eval pass.

## Failure 1 — Electronics refund window was 30 days instead of 15

- **What happened:** The rules engine did not apply the dated addendum `Refund Addendum A-2026-11` to electronics orders. A 20-day-old electronics order was treated as inside a 30-day window instead of outside the 15-day window.
- **Root cause:** The addendum effective date in the policy file and the parser in `app/policy_loader.py` did not agree on the date format. The parsed effective date was empty, so `app/rules.py` saw no active addendum and fell back to `Refund Policy §2` (30 days).
- **Fix:** Normalised the policy metadata to `Effective date: YYYY-MM-DD` and kept an explicit effective-date regex in `app/policy_loader.py`. The evaluator compares the order delivery date with `effective_date("refund_addendum")`. Added rules coverage for the 15-day electronics case, and eval `G1-01` now checks that `refund_addendum#1` is cited and the reply says 15 days.
- **Evidence:** `policies/refund_addendum.md`, `app/policy_loader.py` `effective_date`, `app/rules.py`, eval G1-01 in `evals/results/latest.json`.

## Failure 2 — Tool results caused HTTP 400 on OpenAI-compatible providers

- **What happened:** The LLM path was tested against a local stand-in API that enforces the OpenAI-compatible tool message protocol. Two tests failed: tool result messages had no `tool_call_id`. With a real provider, the request would be rejected with HTTP 400, and the agent would silently fall back to the deterministic rules planner on every message.
- **Root cause:** `app/agent.py` sent `{"role": "tool", "content": ...}` without the matching `tool_call_id` and `name`. A tool message could also follow a deterministic-planner step that had no matching assistant tool call, which the protocol rejects.
- **Fix:** `agent._llm_next_step` keeps the provider tool call ID and appends a normalised assistant tool call. `agent.run_tool_loop` sends `tool_call_id` and `name` in every tool message, and starts a fresh transcript with a short tool-result summary after any deterministic-planner step. `llm.chat` now treats a non-JSON 200 response as a provider error instead of an empty success.
- **Evidence:** `app/agent.py` (`_llm_next_step`, `run_tool_loop`), `app/llm.py`, `tests/test_llm.py` (10 tests against the stand-in API).

## Failure 3 — First live Vercel deploy returned 404 on every path

- **What happened:** After the first deploy, `/`, `/api/health`, `/api/state` and `/docs` all returned FastAPI 404 `{"detail":"Not Found"}`. `/static/app.js` still loaded from the CDN.
- **Root cause:** `vercel.json` rewrote every path to `/api/index`. Vercel's built-in FastAPI support already serves `app/main.py` for all paths; the rewrites replaced that route and sent traffic to the wrong function path.
- **Fix:** Removed the rewrites and `api/index.py`. `vercel.json` now sets `"framework": "fastapi"` and includes `app/static/**`, `policies/**` and `evals/results/**` in the `app/main.py` function. `app/main.py` also seeds at import time when `VERCEL` is set, in case the serverless runtime skips the lifespan hook.
- **Evidence:** commit `3eb2d10`; live `/api/health` returned `{"ok":true,"llm_configured":false}`; `scripts/smoke.py` passed against the live URL.

## Follow-up items

- The live Gemini and Groq providers were not called because no keys were set. The protocol path is tested against a local stand-in API. Add keys in Vercel and run `evals/run_evals.py --live-llm` once to confirm the live model names.
- On Vercel, SQLite lives in `/tmp/opsledger.db` and is per instance. For one shared demo database, use the Render Blueprint or a shared database service.
