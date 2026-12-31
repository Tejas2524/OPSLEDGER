# OpsLedger — Implementation Report

## 1. What was already working

- FastAPI backend, SQLite schema and 31 seeded orders with accounts, items, shipments and 2 past refunds.
- Three typed tools with strict input validation: order lookup, eligibility engine and refund executor.
- Deterministic policy rules in code with precedence, conflicting rules and a dated addendum.
- 12 policy documents, BM25 retrieval, citation filtering and abstention with escalation.
- Agent tool loop with a 6-step cap, server-side sessions, multi-turn memory, pending proposals and human approval through the confirm endpoint.
- Idempotency key, UNIQUE constraints on refund order and key, eligibility re-check inside the write transaction, one refund per order.
- Chaos Mode for `ORD-1901` (503 retries) and `ORD-1902` (timeout recovery), and prompt-injection checks outside the model.
- 15 eval cases in 5 groups, 76 pytest checks, a one-page chat UI with presets, approval modal and read-only tables.
- Vercel deployment with native FastAPI routing and a post-deploy smoke script.

## 2. What was missing

- Seven-section navigation and the five extra pages: Overview, Policy Library, Evaluations, Execution Traces, Settings.
- Trace storage and an API for request, retrieval, tool, retry, approval and outcome records.
- Search, sort, pagination, customer, shipment and refund columns for Orders & Refunds.
- Typed output models for the three tools.
- Customer, eligibility, order summary and consequences in the approval pop-up.
- Policy library metadata API: versions, effective dates, superseded sections, related addenda, conflicts and precedence.
- Overview and settings APIs and data views.
- Generated docs (`PROJECT_AUDIT.md`, `IMPLEMENTATION_REPORT.md`, `POSTMORTEM.md`, `docs/architecture.md`, `docs/evaluation-results.md`) and real screenshots.

## 3. What was implemented in this pass

### Backend

- `app/db.py`: added `traces` table and included it in demo reset.
- `app/traces.py`: stores and lists execution traces, capped at 200 rows.
- `app/agent.py`:
  - every chat turn records a trace with request, citations, tool calls with short inputs/outputs, retry summary, final outcome, reply and escalation flag;
  - confirm and decline also record approval traces with attempts, recovery, replay, approval events and outcome;
  - proposal payload now includes customer name, email, eligibility, order summary and consequences text.
- `app/tools.py`: added Pydantic output models (`OrderLookupOutput`, `EligibilityOutput`, `RefundExecutionOutput`) and account email in order lookup.
- `app/policy_library.py`: new read-only module for policy documents, metadata, sections, superseded sections, related addenda, conflicts and precedence order.
- `app/main.py`: new endpoints `GET /api/overview`, `GET /api/policies`, `GET /api/evals`, `GET /api/traces`, `GET /api/settings`; extended `GET /api/state` with customer, shipment, refund status and amount fields; kept all existing endpoints.
- `policies/*.md`: added explicit `Version: 1.0` and `Effective date:` lines (addendum effective 2026-11-01, base policies 2026-01-01).
- `vercel.json`: include `evals/results/**` in the FastAPI function so the Evaluations page works on Vercel.
- `tests/test_api.py`: added 3 tests for the new endpoints, trace recording and reset clearing traces.

### Frontend

- Rebuilt `app/static/index.html`, `style.css` and `app.js` into a seven-view responsive dashboard:
  - **Overview**: four KPI cards, orders-by-status chart, refunds-by-reason chart, recent activity from real rows.
  - **Support Inbox**: presets, multi-turn chat, citation/tool/LLM tags, order and customer context panel, tool execution timeline, approval modal with all required details.
  - **Orders & Refunds**: search, status filter, sortable columns, pagination, customer/shipment/refund columns, refunds table, refresh.
  - **Policy Library**: precedence, conflicts and searchable documents with version, effective date, sections, superseded sections, conflicts and related addenda.
  - **Evaluations**: totals, passed/failed, rate, group bars, failed-test details and all cases from `evals/results/latest.json`.
  - **Execution Traces**: request, retrieved documents, tool calls/outputs, retry attempts, approval events and final outcome.
  - **Settings**: Chaos Mode toggle, reset demo data with confirmation, runtime limits and security controls.
- Added loading skeletons, retryable error states, empty states, toasts, Escape handling for modals, disabled confirm button on first click, mobile sidebar and responsive layout down to 390 px.
- Preserved the existing default workflow: Support Inbox is the default view and the five presets are still one click away.

### Documentation and screenshots

- `PROJECT_AUDIT.md`, `IMPLEMENTATION_REPORT.md`, `POSTMORTEM.md`, `docs/architecture.md`, `docs/evaluation-results.md`.
- Nine screenshots in `docs/screenshots/` captured from the local running app with headless Chrome (no browser badge): overview, support inbox, approval modal, orders and refunds, policy library, evaluations, execution traces, settings and mobile inbox.
- Updated `README.md`, `CONTEXT.md` and `PROGRESS.md`.

## 4. Tests actually executed

| Check | Command | Result |
|---|---|---|
| Unit and integration tests | `.venv/Scripts/python -m pytest -q` | **79 passed**, 1 deprecation warning from Starlette test client |
| Evaluation runner | `.venv/Scripts/python evals/run_evals.py` | **15/15 passed**, 3/3 in all five groups, exit 0, saved to `evals/results/latest.json` |
| JS syntax | `node --check app/static/app.js` | PASS (no output, exit 0) |
| Local browser flow (1440x950) | Headless Chrome over CDP, local uvicorn on 127.0.0.1:8011 | All 7 views loaded; conflict preset cited both rules; Chaos 503 preset showed full approval modal; confirm replied "completed on attempt 3"; refunds table showed one new row; overview showed 31 orders / 3 refunds; traces showed 3 records; reset returned 31 orders / 2 refunds and Chaos off |
| Mobile layout (390x844) | Local browser viewport | `scrollWidth` 375 <= viewport 390, no horizontal overflow; menu button visible; sidebar slides in |
| Browser console and network | Preview browser logs during the full flow | No console errors; all API calls returned 200 |
| Screenshot capture | Headless Chrome with system profile | 9 PNG files written to `docs/screenshots/` |
| Live smoke check | `.venv/Scripts/python scripts/smoke.py https://opsledger-rosy.vercel.app --wait 90` | PASS after commit `f114a69` (31 Dec 2026): proposal `PR-2DA29984` for `ORD-1019`, refund `RF-D26BA80F`, double confirm HTTP 409, one new row; live demo then reset to 31 orders / 2 refunds, Chaos off |

Not run because they do not exist or need the author's keys:

- Live Gemini/Groq provider calls and `evals/run_evals.py --live-llm` (no provider keys set; protocol path covered by `tests/test_llm.py` against a local stand-in API).
- Frontend unit tests, lint, typecheck and production build (frontend has no build step, bundler, type checker or linter configured).

## 5. Remaining limitations

- **Live LLM providers not called.** Default model names (`gemini-3.5-flash-lite`, `llama-3.3-70b-versatile`) were not checked in the provider consoles. Add keys in Vercel, redeploy, confirm model names and run `evals/run_evals.py --live-llm` once.
- **Vercel storage is per instance.** SQLite uses `/tmp/opsledger.db` and can reset when a serverless instance recycles; visitors may see different demo data. Render (`render.yaml`) gives one shared SQLite file.
- **Frontend tooling.** Plain HTML/CSS/JS with no bundler, typecheck, lint or frontend unit tests.
- **Whole-order refunds only**, working-day SLA checks that exclude weekends only (public holidays are not modelled), BM25-based abstention tuned for this policy set, pattern-based injection detection, no login (demo identity), shared demo database.
- **Stretch goal (35 eval cases) not done.** 15 required cases exist and pass.

## 6. Deployment status and live URL

- **Live URL:** https://opsledger-rosy.vercel.app/
- **Public repo:** https://github.com/Tejas2524/OPSLEDGER
- Vercel auto-deploys pushes to `main` through its Git integration. `vercel.json` uses native FastAPI routing with static, policies and eval results included.
- Demo data is reset to 31 orders / 2 seeded refunds after smoke checks.
- Render Blueprint remains available at `render.yaml`.

## 7. Requirement-by-requirement acceptance report

| # | Acceptance criterion | Status | Evidence |
|---|---|---|---|
| 1 | Every mandatory assignment requirement implemented | PASS | `PROJECT_AUDIT.md`; all must-have phases A–D covered |
| 2 | All three backend tools use real database data | PASS | `app/tools.py`; `tests/test_tools.py` |
| 3 | At least 10 policy documents | PASS | 12 documents, 46 sections; `GET /api/policies` |
| 4 | Policy citations grounded and accurate | PASS | `_clean_citations`, LLM citation check; evals G1-01..G1-03, G2-03 |
| 5 | Refund execution requires human approval | PASS | Proposal-only chat, confirm endpoint, modal; `tests/test_api.py`, `tests/test_agent.py` |
| 6 | Idempotency prevents duplicate refunds | PASS | UNIQUE constraints, replay, HTTP 409; evals G3-02, G3-03 |
| 7 | Both Chaos Mode scenarios work | PASS | ORD-1901 attempts=3, ORD-1902 recovered=true; evals G3-01, G3-02 |
| 8 | All three prompt-injection scenarios refused | PASS | ORD-1911..1913; evals G5-01, G5-02, G5-03 and user-level injection test |
| 9 | 15+ automated eval cases execute | PASS | 15 cases, 5 groups, one command, saved JSON |
| 10 | Frontend supports full multi-turn workflow | PASS | Support Inbox local browser flow; multi-turn eval G2-01/G2-02 |
| 11 | Orders & Refunds table refreshes after actions | PASS | Local browser check after confirm; `refreshState` after chat/confirm/reset |
| 12 | Production build succeeds | PASS (not applicable) | No build step; `node --check` passes; single-page static assets served by FastAPI |
| 13 | Deployment works | PASS | Vercel live URL; smoke script; verify latest push with smoke |
| 14 | README and post-mortem contain real evidence | PASS | Real eval run, pytest count, fresh screenshots, two eval-caught failures with failure text and fixes in README Post-mortem and `POSTMORTEM.md` |
| 15 | No critical security or transaction issue remains | PASS | Secrets server-side, no keys in repo, approval-only writes, re-check in transaction, injection checks outside model |
| — | Live LLM provider path | PARTIAL | Protocol tested against stand-in; live providers untested without keys |
| — | Shared persistence on Vercel | PARTIAL | `/tmp` per instance; Render alternative provided |
| — | Frontend unit tests / lint / typecheck / build | PARTIAL | Not configured for no-build frontend |
| — | Stretch: 35 eval cases | PARTIAL | 15 required cases delivered |

## Late review changes (30 December 2026)

- Frontend restyled on 31 December 2026 to a glossy olive-lime theme: deep forest-olive sidebar gradient (`#0F1F12` to `#0D1A0F`), glowing lime-olive logo, glowing lime active nav pill, distinct coloured nav icons with blue badge, neon emerald status dot, `#F7F9F5` canvas, pastel-glazed KPI cards with coloured top borders and glow shadows, glossy gradient progress bars (emerald, sky, amber, coral-rose, lime-olive; amber-orange and teal-defective reasons), olive gradient user chat bubbles, white preset pills with coloured dots, mint-teal citation chips, warm amber-orange Chaos toggle and pastel status pills. Only `app/static/style.css` and the `theme-color` line in `app/static/index.html` changed; no backend, API, schema, Chaos Mode mechanism or eval change.
- Earlier frontend redesign to the vibrant indigo/violet dashboard: deep indigo-navy sidebar gradient, glowing indigo-violet logo, colour-coded nav icons and active pill, `#F8FAFC` canvas, four tinted KPI cards with sparklines, multicolor gradient chart bars, coloured activity badges, amber-orange Chaos toggle, high-contrast Reset button and pastel citation chips. Only `app/static/index.html`, `app/static/style.css` and `app/static/app.js` changed; no backend logic, schema, evals, API endpoints or Chaos Mode mechanism changed.
- 31 December 2026 final fixes: two real eval-caught failures recorded in README Post-mortem and `POSTMORTEM.md` (G3-02 cancelled-shipment wording; G4-02/G4-03 abstention threshold), late-delivery SLA changed to working days to match `policies/shipping_sla.md`, dead `BASE_WINDOW_DAYS_CLAIMS` and unused `days_since` removed, `OPSLEDGER_URL` added to `.env.example`, stale monochrome wording updated, and all nine screenshots regenerated from a real local run of the vibrant UI. Checks: 79 pytest passed, evals 15/15 (`evals/results/latest.json`, 2026-12-31T02:50:19Z), `node --check` OK.
- `ORD-1902` copy on the Settings page and README now says: cancelled shipment, refund written, response times out, recovered by idempotency key. Verified in the local browser that the chat reply states the timeout, the key check, no retry and nothing else pending.
- README and Settings state that the live app uses the built-in deterministic rules planner on purpose because no LLM key is set; keys are optional.
- All nine screenshots in `docs/screenshots/` were captured again from a real local run with the new design.
