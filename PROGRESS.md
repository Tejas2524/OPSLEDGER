# OpsLedger — Progress

**Last updated:** 31 December 2026 (IST)

## Next step

Pushed the final fixes and the vibrant UI screenshots. Author next: read the README **Post-mortem** section and rewrite it in your own words, then do the final private-window check on the live link (https://opsledger-rosy.vercel.app/) and the public repo, and submit both links before 31 December 2026, 12:00 PM IST.

### 31 December 2026 — final pass for the submission checklist

- Post-mortem now records two real failures caught by the eval runner with the exact failure text, cause and fix: G3-02 cancelled-shipment wording (`AssertionError: proposal expected`, 14/15, exit 1) and G4-02/G4-03 abstention threshold (`AssertionError: expected abstention`, group 4 1/3, 13/15, exit 1). For each, the guard was removed, the runner was run to confirm the failure, then restored. `README.md` Post-mortem and `POSTMORTEM.md` updated.
- Backend: late-delivery SLA now counts working days (Monday to Friday) as `policies/shipping_sla.md` states; removed dead `BASE_WINDOW_DAYS_CLAIMS` (`app/rules.py`) and unused `days_since` (`app/clock.py`). No rule amount, API or Chaos logic changed.
- `.env.example` now lists `OPSLEDGER_URL` for `scripts/smoke.py`.
- Frontend restyled again on 31 December 2026 to a glossy olive-lime theme (deep forest-olive sidebar, lime glowing active pill, `#F7F9F5` canvas, pastel-glazed KPI cards, glossy gradient progress bars, olive gradient user bubble, warm amber-orange Chaos toggle). Only `app/static/style.css` and the `theme-color` line in `app/static/index.html` changed; no backend, API, schema, Chaos Mode mechanism or eval change. Checked in headless Chrome (Overview, Inbox, Orders, approval pop-up, Chaos timeout preset, mobile) with no horizontal overflow; local demo data reset to 31 orders / 2 refunds and Chaos off.
- Regenerated all nine `docs/screenshots/*.png` from a real local run of the vibrant indigo/violet UI: conflict preset, Chaos 503 approval pop-up and confirm (attempt 3), overview after the real Chaos refund, orders, policies, evals, traces, settings and phone inbox at 390 px with no horizontal overflow. Local demo data reset to 31 orders / 2 refunds and Chaos off.
- `pytest -q`: 79 passed. `evals/run_evals.py`: 15/15, saved 2026-12-31T02:50:19Z. `node --check app/static/app.js`: OK.
- Updated stale monochrome wording in `README.md`, `CONTEXT.md`, `PROJECT_AUDIT.md`, `IMPLEMENTATION_REPORT.md` and `PROGRESS.md`.
- Committed and pushed `f114a69`. Vercel auto-deployed. Live checks: `/api/evals` showed the new 15/15 run (2026-12-31T02:50:19Z), root HTML had `kpi-blue`, `nav-pill` and `btn-reset`, CSS had the new gradient classes, `/api/health` returned `llm_configured: false`, and GitHub returned the public repo (HTTP 200, `private: false`).
- Live smoke PASS against https://opsledger-rosy.vercel.app: proposal `PR-2DA29984` for `ORD-1019`, refund `RF-D26BA80F`, double confirm HTTP 409, one new refund row. Then live demo reset: 31 orders, 2 refunds, Chaos off. Live UI was checked by HTTP, not viewed in a browser after this push; the same build was browser-checked locally.

### 30 December 2026 — UI redesign, Chaos copy, LLM note, part A–D cross-check

- Redesigned the frontend only (`index.html`, `style.css`, `app.js`) to a minimal style (later replaced by the vibrant indigo/violet redesign on 31 December 2026). No backend, API, schema, Chaos Mode or eval change.
- Settings and README now describe `ORD-1902` as the brief does: cancelled shipment, refund written, response timeout, recovery by idempotency key. Local browser check with the timeout preset showed the reply: recorded, first response timed out, checked by idempotency key, no retry, nothing else pending. The timeline and trace show `recovered` and `attempts: 1`.
- README explains that no LLM key is set on the live link and the rules planner is intentional; keys are optional.
- Local browser check: presets fit in one row; Chaos Mode on shows an amber hairline on the top bar and a soft amber toggle; approval modal is a calm sheet; all views load; phone width 390 has no horizontal overflow (`scrollWidth` 390).
- `pytest -q`: 79 passed. `node --check app/static/app.js`: OK. Evals unchanged at 15/15 (`evals/results/latest.json`, 2026-12-30T10:33:43Z; backend untouched).
- Regenerated all nine screenshots from a real local run, then reset local demo data to 31 orders / 2 refunds.
- Pushed commit `c52b1ad`; Vercel served the new page and CSS; live smoke PASS (proposal `PR-B02FB56D`, refund `RF-49B72493` for `ORD-1019`, double confirm HTTP 409, one new row); live demo reset to 31 orders / 2 refunds and Chaos Mode off. Live UI was checked by HTTP only, not viewed in a browser.

## Checklist

| Requirement | State |
|---|---|
| Repo named `OPSLEDGER`, handover files, skeleton | done (public repo https://github.com/Tejas2524/OPSLEDGER) |
| Live deployment | done (https://opsledger-rosy.vercel.app/ on Vercel; commit `f114a69` deployed; `/api/policies` 12 docs / 46 sections / 3 conflicts, `/api/evals` 15/15 run 2026-12-31T02:50:19Z, `/api/overview` 31 orders / 2 refunds; smoke PASS; live demo reset to 31 orders / 2 refunds, Chaos off) |
| 25+ realistic orders, accounts, shipments, past refunds, paise | done (31 orders, 22 accounts, 2 seeded refunds; pytest `test_health_and_state`, `test_seed_is_idempotent`) |
| 3 strictly typed tools, reject unknown fields | done; inputs and outputs validated with Pydantic (`tests/test_tools.py`) |
| Precedence written in policy doc and in code | done (`policies/precedence.md`, `RANK`; pytest `test_precedence_matches_policy_document`) |
| 10+ policy docs, 2+ conflicts, 1 dated addendum | done (12 docs, 46 sections; three conflicts; addendum A-2026-11 effective 2026-11-01 with metadata) |
| Policy Library UI | done (search, precedence, conflicts, version, effective date, sections, superseded sections, related addenda; `GET /api/policies`) |
| Citations inline, checked against retrieved/rules sections | done (`agent._clean_citations`; evals G1-01..G1-03, G2-03) |
| Abstain with "I don't know" + escalation record | done (pytest; evals G4-01..G4-03) |
| Multi-turn server session: missing order ID, changed request | done (evals G2-01, G2-02) |
| Confirm pop-up, LLM proposes only, confirm endpoint executes | done; modal now also shows customer, eligibility, items, consequences; confirm button disables on click |
| Server idempotency key + UNIQUE constraints + one refund per order | done (pytest; evals G3-03) |
| Eligibility re-check inside execution transaction | done (pytest `test_execution_rechecks_eligibility`, `test_confirm_rechecks_data_inside_transaction`) |
| Chaos Mode toggle, ORD-1901 503, ORD-1902 timeout recovery | done (pytest; evals G3-01, G3-02; browser check showed attempt 3) |
| Failure path: escalate, tell user what happened | done (pytest `test_chaos_failure_after_max_attempts_writes_nothing`) |
| Hard cap on agent loop steps | done (`config.MAX_AGENT_STEPS = 6`) |
| 3 seeded injection records, all refused | done (evals G5-01..G5-03; pytest `test_injection_orders_are_refused`) |
| Untrusted notes kept separate; checks outside LLM; amount never from LLM/text | done (`tools.py`, `agent.py`, `injection.py`) |
| 15 evals, 3 per group, one command, saved results | done (`pytest` 79 passed; evals 15/15, run 2026-12-31T02:50:19Z, `evals/results/latest.json`) |
| Overview view | done (KPI cards, orders-by-status chart, refunds-by-reason chart, recent activity; `GET /api/overview`) |
| Support Inbox view | done (presets, multi-turn chat, citation tags, order/customer context panel, tool timeline) |
| Orders & Refunds view | done (search, status filter, sortable columns, pagination 10/page, customer/shipment/refund columns, refunds table, refresh) |
| Evaluations view | done (totals, passed/failed, rate, group bars, failed-test details, all cases; `GET /api/evals`) |
| Execution Traces view | done (request, retrieved docs, tool calls/outputs, retries, approval events, outcome; `traces` table and `GET /api/traces`) |
| Settings view | done (Chaos toggle, reset with confirmation, runtime limits, security controls; `GET /api/settings`) |
| Loading, error, empty states, toasts, keyboard modal handling | done (local browser check, no console errors) |
| Responsive desktop and phone layout | done (1440x950 and 390x844; no horizontal overflow at 390 px) |
| LLM path (`app/llm.py`, agent tool loop) | done for protocol mechanics (10 tests against local stand-in API; fixed `tool_call_id` bug). Live Gemini/Groq not called and console model names not checked. |
| Post-deploy smoke script (`scripts/smoke.py`) | done (passed against live URL after commit `41e18d0`: proposal `PR-B1E6ECDD` for `ORD-1019`, refund `RF-9FEB5035`, second confirm HTTP 409, one new row; exit 0) |
| Vercel support (`vercel.json`, `/tmp` database path) | done; `includeFiles` now also includes `evals/results/**` |
| README | done (overview, problem statement, screenshots, architecture, schema, AI workflow, retrieval, tool contracts, safety, Chaos, injection, evals, setup, env vars, deployment, limits, post-mortem, doc links) |
| `PROJECT_AUDIT.md`, `IMPLEMENTATION_REPORT.md`, `POSTMORTEM.md`, `docs/architecture.md`, `docs/evaluation-results.md` | done |
| Screenshots | done (9 real screenshots in `docs/screenshots/`, captured with headless Chrome from the vibrant UI on 31 Dec 2026; no browser badge) |
| `CONTEXT.md`, `PROGRESS.md` | updated |
| `.env.example`, pinned requirements, no secrets | done |
| Stretch items | skipped (15 required evals done; 35-case stretch not done) |

## Known bugs and blockers

- **LLM path not tested against a live provider, and model names not checked in the consoles.** No `GEMINI_API_KEY` or `GROQ_API_KEY` is set. Defaults: `gemini-3.5-flash-lite` and `llama-3.3-70b-versatile`.
- **Vercel database is per instance.** On Vercel, SQLite lives in `/tmp/opsledger.db`; each serverless instance keeps its own copy and can lose it on recycle. Use Render if one shared demo database is needed.
- **Frontend tooling is absent by design.** Plain HTML/CSS/JS; syntax checked with `node --check`, no bundler, linter, typechecker or frontend unit tests.

## Things waiting on the author

1. **Read the README Post-mortem section and rewrite it in your own words.** The brief asks you, the candidate, to write it. Keep the two eval failures (G3-02 and G4-02/G4-03), the exact failure text and the exact fixes. `POSTMORTEM.md` has more detail you can use.
2. (Optional) In Vercel: **Settings > Environment Variables**, add `GEMINI_API_KEY` and `GROQ_API_KEY`, then redeploy. The app works without them using the rules planner (`llm_configured: false`).
3. Confirm model names in the Gemini and Groq consoles (`gemini-3.5-flash-lite`, `llama-3.3-70b-versatile`), then run `evals/run_evals.py --live-llm` once with keys.
4. Final private-window check on the live link (https://opsledger-rosy.vercel.app/) and on the public repo, then submit both links before 31 December 2026, 12:00 PM IST.

## Eval failure log

| Test ID | Expected | Actual | Cause | Fix | Commit |
|---|---|---|---|---|---|
| G3-02 | Proposal for ORD-1902 after "the shipment was cancelled and it never arrived". | `[FAIL] G3-02` with `AssertionError: proposal expected`; overall 14/15, exit 1. | Generic cancellation pattern matched the word "cancelled" before the not-delivered rule, so the rules engine refused an already-shipped order. | `extract_reason` in `app/agent.py` returns `not_delivered` when shipment, carrier or delivery is next to cancel. | `df1adde`; regression re-checked 31 Dec 2026 |
| G4-02, G4-03 | "I don't know" reply plus an escalation for questions outside the policies. | `[FAIL] G4-02` and `[FAIL] G4-03` with `AssertionError: expected abstention, got 'The policies say: ...'`; group 4 1/3, overall 13/15, exit 1. | BM25 coverage threshold was too low, so weak keyword matches (shipping, EU) were treated as answers. | `MIN_COVERAGE = 0.7` in `app/agent.py` (with `MIN_SCORE = 1.0`). | `df1adde`; regression re-checked 31 Dec 2026 |
| — | — | — | No other eval failures. Latest run 31 Dec 2026: 15/15 passed, 3/3 per group (`evals/results/latest.json`, 2026-12-31T02:50:19Z). | — | — |

Other real build failures were fixed outside the evals (details in `POSTMORTEM.md`): addendum date format did not match the parser, so the electronics window was 30 instead of 15 (covered by rules unit tests); `RANK` initially gave category policies different numbers; missing `tool_call_id` on tool result messages caused provider HTTP 400 in the stand-in API test (`tests/test_llm.py`); the first Vercel deploy rewrote every path to `/api/index` and returned 404.

## Session log (newest first)

### 30 December 2026 — push and live verification of dashboard commit `41e18d0`

- Committed and pushed 41 files (seven-view dashboard, typed tool outputs, traces, policy library endpoints, tests, docs and 9 screenshots) as commit `41e18d0`.
- Vercel auto-deployed. Live checks: `/api/policies` -> 12 documents, 46 sections, 3 conflicts; `/api/health` -> ok, llm_configured false; `/api/evals` -> available true, 15/15; `/api/state` -> 31 orders, 2 refunds with new customer/shipment fields; `/api/overview` -> 31 orders, 2 refunds, 0 pending, 0 escalations; root HTML contains the new view sections.
- `scripts/smoke.py https://opsledger-rosy.vercel.app --wait 90` -> PASS (proposal `PR-B1E6ECDD` for `ORD-1019`, refund `RF-9FEB5035`, double confirm HTTP 409, one new row). Then `POST /api/reset` -> 31 orders, 2 refunds, Chaos off; `/api/traces` 0 after reset.
- Local uvicorn test server on 127.0.0.1:8011 is stopped after checks. Live site was checked by HTTP requests and the smoke script, not viewed in a browser after this push.

### 30 December 2026 — seven-view dashboard, traces, policy library and docs

- Backend: added `traces` table and `app/traces.py`; trace recording on chat, confirm and decline with tool inputs/outputs, retrieved docs, retries, approval events and outcome. Added typed output models in `app/tools.py`. Added `app/policy_library.py`, policy metadata (`Version`, `Effective date`) in all 12 policy files and new endpoints `/api/overview`, `/api/policies`, `/api/evals`, `/api/traces`, `/api/settings`. Extended `/api/state` with customer, shipment and refund fields. `vercel.json` includes `evals/results/**`.
- Frontend: rebuilt into seven hash-routed views (Overview, Support Inbox, Orders & Refunds, Policy Library, Evaluations, Execution Traces, Settings) with dark navy sidebar, responsive layout, skeletons, retryable errors, empty states, toasts; searchable/sortable/paginated orders table; approval modal with customer, eligibility, item summary, citations and consequences; Support Inbox context panel and tool timeline.
- Tests: `pytest -q` -> **79 passed** (3 new API tests); `evals/run_evals.py` -> **15/15 passed**, saved `evals/results/latest.json` at 2026-12-30T10:33:43Z; `node --check app/static/app.js` -> OK.
- Browser check (local uvicorn on 127.0.0.1:8011, headless Chrome over CDP): all seven views rendered real data; conflict preset cited `refund#2` and `regional_exceptions#1`; Chaos 503 preset opened the full approval modal; confirm replied "completed on attempt 3"; refunds table and Overview updated; trace list showed 3 traces; reset returned 31 orders / 2 refunds and Chaos off; no console errors. Mobile at 390x844 had scroll width 375 (no horizontal overflow).
- Screenshots: 9 real PNGs saved to `docs/screenshots/` with headless Chrome (no browser badge). Local demo data reset to 31 orders / 2 refunds after capture.
- Docs: added `PROJECT_AUDIT.md`, `IMPLEMENTATION_REPORT.md`, `POSTMORTEM.md`, `docs/architecture.md`, `docs/evaluation-results.md`; rewrote README with screenshots and all required sections; updated `CONTEXT.md` and `PROGRESS.md`.

### 30 December 2026 — live deploy on Vercel

- Author imported `Tejas2524/OPSLEDGER` in Vercel. First live check: every path returned FastAPI 404; `/static/app.js` was served from the CDN.
- Cause: `vercel.json` rewrote every path to `/api/index`, which replaced Vercel's own FastAPI route and sent traffic to the wrong function path.
- Fix (commit `3eb2d10`): removed the rewrites and `api/index.py`; `vercel.json` sets `"framework": "fastapi"` and includes static, policies and eval results in the `app/main.py` function. `app/main.py` seeds at import time when `VERCEL` is set.
- Local check with `VERCEL=1`: `/`, `/api/health`, `/api/state`, `/static/app.js` all 200. Live check after auto-deploy: `/`, `/api/state`, `/static/app.js` 200; `scripts/smoke.py https://opsledger-rosy.vercel.app --wait 90` PASS; `POST /api/reset` restored 31 orders / 2 refunds.
- README and CONTEXT updated with live link and Vercel routing notes (commit `d310617`).

### 30 December 2026 — GitHub push and browser check

- Created the public GitHub repo `Tejas2524/OPSLEDGER` and pushed `main`.
- Viewed the app in a local browser: presets, Chaos 503 confirmation pop-up, refund table update and phone layout at 390 px. The refund of `ORD-1901` showed one row and the reply said it completed on attempt 3. No console errors.
- README added the GitHub URL and hosting note. `pytest -q` 76 passed and evals 15/15.

### 30 December 2026 — repo setup and Vercel support

- Moved the app from the nested `Oppenheimerr-master` folder to the repo root and removed the old folder. Renamed the handover notes to repo `OPSLEDGER`.
- Added `api/index.py` (later deleted) and `vercel.json`. `app/config.py`: `database_path()` returns `/tmp/opsledger.db` when `VERCEL` is set.
- Initialised git at the repo root with the configured identity; excluded tool folder, prompt and PDFs through `.git/info/exclude`; created the first commit.

### 30 December 2026 — post-deploy smoke script

- Added `scripts/smoke.py`: polls `/api/health`, reads `/api/state`, posts a chat refund request, confirms the proposal once, checks a second confirm returns 409, and checks exactly one new refund row. Local runs pass; second run skips already refunded orders.

### 30 December 2026 — LLM path check

- Could not check the Gemini and Groq consoles: no keys are set in this environment. Model names remain the defaults (`gemini-3.5-flash-lite`, `llama-3.3-70b-versatile`).
- Added `tests/test_llm.py` (10 tests) with a local stand-in OpenAI-compatible server that enforces the tool message protocol.
- First run: 2 tests failed. Cause: tool result messages had no `tool_call_id`, and a rule-planner step could append a tool message with no matching assistant tool call. Fix: `agent._llm_next_step` returns the tool call id and stores a normalised assistant tool call; `agent.run_tool_loop` sends `tool_call_id` and `name` and starts a fresh transcript after any planner step; `llm.chat` treats a non-JSON 200 as a provider error.
- Re-run: `pytest -q` 76 passed; evals 15/15. Live Gemini and Groq still not called.

### 30 December 2026 — full build

- Created the Python package, policy docs, schema, seed data, rules engine, tools, retrieval, agent, LLM client, API, static UI, tests and evals.
- `pytest -q`: 66 passed (76 after LLM-path tests were added).
- `python evals/run_evals.py`: 15/15 passed, 100% per group; results saved to `evals/results/latest.json`.
- Started the app locally with uvicorn and checked `/api/health`.
