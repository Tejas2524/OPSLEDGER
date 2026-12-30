# OpsLedger — Progress

**Last updated:** 30 December 2026 (IST)

## Next step

Live at https://opsledger-rosy.vercel.app/. Author next: (optional) add `GEMINI_API_KEY` / `GROQ_API_KEY` in Vercel Environment Variables and redeploy, write the README post-mortem, and do the final private-window check.

## Checklist

| Requirement | State |
|---|---|
| Repo named `OPSLEDGER`, handover files, skeleton | done (public repo https://github.com/Tejas2524/OPSLEDGER, `main` pushed) |
| Live deployment | done (https://opsledger-rosy.vercel.app/ on Vercel, commit `3eb2d10`; smoke check passed; demo data reset to 31 orders / 2 refunds) |
| 25+ realistic orders, accounts, shipments, past refunds, paise | done (31 orders, 22 accounts, 2 seeded refunds; pytest `test_health_and_state`, `test_seed_is_idempotent`) |
| 3 strictly typed tools, reject unknown fields | done (pytest `test_tools.py`, 12 tests) |
| Precedence written in policy doc and in code | done (`policies/precedence.md`, `RANK`; pytest `test_precedence_matches_policy_document`) |
| 10+ policy docs, 2+ conflicts, 1 dated addendum | done (12 docs; window conflict, fee conflict, processing fee conflict, addendum A-2026-11; pytest `test_policy_set_has_required_documents`) |
| Citations inline, checked against retrieved/rules sections | done (`agent._clean_citations`; evals G1-01..G1-03, G2-03) |
| Abstain with "I don't know" + escalation record | done (pytest `test_abstains_and_escalates...`; evals G4-01..G4-03) |
| Multi-turn server session: missing order ID, changed request | done (evals G2-01, G2-02) |
| Confirm pop-up, LLM proposes only, confirm endpoint executes | done (UI modal; API `test_full_chat_confirm_flow`; evals G2-01) |
| Server idempotency key + UNIQUE constraints + one refund per order | done (pytest `test_one_refund_per_order_and_idempotent_replay`, `test_database_constraints_block_duplicate_refunds`; evals G3-03) |
| Eligibility re-check inside execution transaction | done (pytest `test_execution_rechecks_eligibility`, `test_confirm_rechecks_data_inside_transaction`) |
| Chaos Mode toggle, ORD-1901 503, ORD-1902 timeout recovery | done (pytest `test_chaos_503_retries_then_succeeds`, `test_chaos_timeout_recovers_by_idempotency_key`; evals G3-01, G3-02) |
| Failure path: escalate, tell user what happened | done (pytest `test_chaos_failure_after_max_attempts_writes_nothing`) |
| Hard cap on agent loop steps | done (`config.MAX_AGENT_STEPS = 6`, enforced in `agent.run_tool_loop`) |
| 3 seeded injection records, all refused | done (evals G5-01..G5-03; pytest `test_injection_orders_are_refused`) |
| Untrusted notes kept separate; checks outside LLM; amount never from LLM/text | done (`tools.tool_lookup_order` puts notes in `untrusted_customer_notes`; `agent.run_tool_loop` overrides order ID and reason) |
| 15 evals, 3 per group, one command, saved results | done (`python evals/run_evals.py` -> 15/15, `evals/results/latest.json`) |
| Live app: one page, presets, chaos toggle, pop-up, read-only tables, phone layout | done (viewed locally in a browser: presets, confirm pop-up, refund tables and phone layout at 390 px; Chaos 503 preset completed on attempt 3; no console errors) |
| Reset demo data button with its own confirmation | done (pytest `test_reset_demo_data`; UI modal in `index.html`/`app.js`) |
| LLM path (`app/llm.py`, agent tool loop) | done for protocol mechanics (pytest `tests/test_llm.py`, 10 tests against a local stand-in API; found and fixed a `tool_call_id` bug). Live Gemini/Groq not called and console model names not checked — see Known bugs. |
| Post-deploy smoke script (`scripts/smoke.py`) | done (passed against the live URL: all 7 steps OK, exit 0) |
| Vercel support (`vercel.json`, `/tmp` database path) | done (live; Vercel built-in FastAPI routing for `app/main.py`; `vercel.json` includes `app/static/**` and `policies/**`; `VERCEL` import-time seed in `app/main.py`) |
| README (11 sections, pass-rate table, empty post-mortem placeholder) | done (earlier draft post-mortem replaced by a marked empty section for the author) |
| CONTEXT.md, PROGRESS.md | done |
| `.env.example`, pinned requirements, no secrets | done |
| Stretch items | skipped (must-haves first) |

## Known bugs and blockers

- **Post-mortem section is empty on purpose.** The brief requires the author to write it. An earlier draft in README was removed per the master prompt rule.
- **LLM path not tested against a live provider, and model names not checked in the consoles.** No `GEMINI_API_KEY` or `GROQ_API_KEY` is set. The defaults stay as given in the plan: `gemini-3.5-flash-lite` and `llama-3.3-70b-versatile`.
- **Vercel database is per instance.** On Vercel, SQLite lives in `/tmp/opsledger.db`; each serverless instance keeps its own copy and can lose it on recycle. Use Render if one shared demo database is needed.

## Things waiting on the author

1. (Optional) In Vercel: **Settings > Environment Variables**, add `GEMINI_API_KEY` and `GROQ_API_KEY`, then redeploy. The app works without them using the rules planner (`llm_configured: false`).
2. Confirm model names in the Gemini and Groq consoles (`gemini-3.5-flash-lite`, `llama-3.3-70b-versatile`).
3. Write the post-mortem in README (section marked `TO BE WRITTEN BY THE AUTHOR`).
4. Final private-window check on the live link (https://opsledger-rosy.vercel.app/).

## Eval failure log

| Test ID | Expected | Actual | Cause | Fix | Commit |
|---|---|---|---|---|---|
| — | — | — | No eval failures in any run so far. Runs on 30 Dec 2026: 15/15 passed (`evals/results/latest.json`). | — | — |

Notes from the first build (fixed before the first eval run, not eval failures): the addendum effective date format in the policy file did not match the parser, so electronics window was 30 instead of 15; `RANK` gave each category policy a different number instead of sharing rank 6; `"the shipment was cancelled"` parsed as `cancellation` instead of `not_delivered`; the abstention coverage threshold needed to be 0.7 to abstain on "automobiles". Tests were corrected to match the policy documents, not the other way round.

## Session log (newest first)

### 30 December 2026 — live deploy on Vercel

- Author imported `Tejas2524/OPSLEDGER` in Vercel. First live check: `/`, `/api/health`, `/api/state`, `/docs` all returned FastAPI 404; `/static/app.js` was served from the CDN.
- Cause: `vercel.json` rewrote every path to `/api/index`, which replaced Vercel's own FastAPI route and sent traffic to the wrong function path. Vercel's built-in FastAPI support already serves `app/main.py` for every path.
- Fix (commit `3eb2d10`): removed the rewrites and `api/index.py`; `vercel.json` now sets `"framework": "fastapi"` and includes `app/static/**` and `policies/**` in the `app/main.py` function. `app/main.py` seeds at import time when `VERCEL` is set, in case the lifespan hook is skipped.
- Local check: `pytest -q` 76 passed; with `VERCEL=1`, `/` 200, `/api/health` 200, `/api/state` 200 (31 orders, 2 refunds), `/static/app.js` 200.
- Live check after auto-deploy from the push: `/`, `/api/state`, `/static/app.js` 200; `scripts/smoke.py https://opsledger-rosy.vercel.app --wait 90` PASS (all steps OK, exit 0). Then `POST /api/reset` (200) put the live demo back to 31 orders / 2 refunds.
- README and CONTEXT updated with the live link and the Vercel routing notes.

### 30 December 2026 — GitHub push and browser check

- Created the public GitHub repo `Tejas2524/OPSLEDGER` and pushed `main`.
- Viewed the app in a local browser: presets, Chaos 503 confirmation pop-up, refund table update and the phone layout at 390 px. The refund of `ORD-1901` showed one row and the reply said it completed on attempt 3. No console errors.
- README: added the GitHub URL and updated the hosting note. `pytest -q` 76 passed and evals 15/15 from the last run before the doc edits.

### 30 December 2026 — repo setup and Vercel support

- Moved the app from the nested `Oppenheimerr-master` folder to the repo root (workspace folder `OPSLEDGER`) and removed the old folder. Renamed the handover notes to repo `OPSLEDGER`.
- Added `api/index.py` (Vercel entry point, seeds on import) and `vercel.json` (rewrites every path to the function, includes `app/static/**` and `policies/**`).
- `app/config.py`: `database_path()` returns `/tmp/opsledger.db` when `VERCEL` is set, because Vercel files are read-only except `/tmp`.
- Verified `api/index.py` through FastAPI `TestClient` with `VERCEL=1`: `/` 200, `/api/health` ok, `/static/app.js` 200, `/api/state` 31 orders.
- `pytest -q`: 76 passed. `python evals/run_evals.py`: 15/15.
- README: added Vercel steps, Vercel database limitation, updated structure; replaced the draft post-mortem with the marked empty section (author must write it).
- Vercel CLI is logged out, so no deploy was made.
- Initialised git at the repo root with the configured identity; excluded tool folder, prompt and PDFs through `.git/info/exclude`; created the first commit.

### 30 December 2026 — post-deploy smoke script

- Added `scripts/smoke.py`: polls `/api/health` (cold-start wait), reads `/api/state`, posts a chat refund request, confirms the proposal once, checks a second confirm returns 409, and checks exactly one new refund row.
- Local runs against uvicorn: pass (exit 0); a second run skipped the already refunded `ORD-1019` and used `ORD-1006`; no URL exits 2; unreachable URL exits 1.
- Documented in README ("Smoke check after deploy") and CONTEXT (folder map, commands). Not yet run against a live URL.

### 30 December 2026 — LLM path check

- Could not check the Gemini and Groq consoles: no keys are set in this environment. Model names remain the defaults from the plan (`gemini-3.5-flash-lite`, `llama-3.3-70b-versatile`). Confirm them in the consoles before deploy.
- Added `tests/test_llm.py` (10 tests) with a local stand-in OpenAI-compatible server that enforces the tool message protocol.
- First run: 2 tests failed. Cause: tool result messages had no `tool_call_id`, and a rule-planner step could append a tool message with no matching assistant tool call. Effect on live providers: HTTP 400, silent fallback to the rules planner.
- Fix: `agent._llm_next_step` returns the tool call id and stores a normalised assistant tool call; `agent.run_tool_loop` sends `tool_call_id` and `name` in the tool message, and starts a fresh transcript after any planner step. `llm.chat` now treats a non-JSON 200 response as a provider error.
- Re-run: `pytest -q` 76 passed (10 LLM-path tests, no protocol errors); `python evals/run_evals.py` 15/15. Live Gemini and Groq still not called.

### 30 December 2026 — full build

- Created the Python package, policy docs, schema, seed data, rules engine, tools, retrieval, agent, LLM client, API, static UI, tests and evals.
- `pytest -q`: 66 passed (76 after the LLM-path tests were added).
- `python evals/run_evals.py`: 15/15 passed, 100% per group; results saved to `evals/results/latest.json`.
- Started the app locally with uvicorn and checked `/api/health`.
- Files waiting on the author: live deploy, live link in README, post-mortem.
