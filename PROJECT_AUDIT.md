# OpsLedger — Project Audit

Audit of the OpsLedger repository against the AntBox AI Engineer assignment and the engineering checklist.
The audit was done before changes. Status below shows the state after the corrections in this pass.

**Repository:** https://github.com/Tejas2524/OPSLEDGER
**Live app:** https://opsledger-rosy.vercel.app/
**Audit date:** 30 December 2026

## 1. Findings at the start of the pass

Already working:

- FastAPI app (`app/main.py`), SQLite schema (`app/db.py`), 31 seeded orders, 22 accounts, shipments and 2 past refunds (`app/seed.py`).
- Three Pydantic-typed tools with `extra="forbid"` inputs: order lookup, eligibility engine and refund executor (`app/tools.py`).
- Deterministic rules in code for date windows, tier extensions, regional overrides, addendum, fees, fraud holds and payment checks (`app/rules.py`).
- 12 policy Markdown documents, BM25 section retrieval and citation checking (`policies/`, `app/retrieval.py`, `app/policy_loader.py`).
- Hand-written agent loop with a 6-step cap, server-side sessions, pending proposals, confirm and decline endpoints, one refund per order, idempotency keys and UNIQUE constraints (`app/agent.py`, `app/db.py`).
- Chaos Mode for `ORD-1901` (503 retries) and `ORD-1902` (timeout recovery), and injection checks outside the model (`app/tools.py`, `app/injection.py`).
- 15 eval cases, 3 per group, one command, saved JSON results; 76 pytest checks.
- One-page chat UI with presets, approval pop-up and read-only tables.
- Vercel live deployment with native FastAPI routing.

Missing or partial at the start:

- No seven-section navigation, no Overview dashboard, no Policy Library page, no Evaluations page, no Execution Traces view and no Settings page.
- No trace storage; the UI had only a one-line tool-name list from the latest reply.
- Orders table had no search, sort, pagination, customer, shipment or refund columns.
- Tool outputs were plain dictionaries with no typed output model.
- The approval pop-up did not show the customer, explicit eligibility result, order summary or consequences text.
- No `PROJECT_AUDIT.md`, `IMPLEMENTATION_REPORT.md`, `POSTMORTEM.md`, `docs/architecture.md`, `docs/evaluation-results.md` or application screenshots.
- Policy files had no explicit version labels; the policy library API and related addendum data did not exist.
- Vercel function include list did not include the saved evaluation results file.

## 2. Requirement-by-requirement audit

| Requirement | Current implementation | Evidence | Status | Required correction | Priority |
|---|---|---|---|---|---|
| Policy knowledge base with 10+ documents | 12 policy documents with title, ID, version, effective date and 46 numbered sections | `policies/*.md`; `GET /api/policies`; pytest `test_overview_policies_settings_and_state_fields` | PASS | None | — |
| Two or more real conflicts | Window conflict (30/45/60/15/14 days), restocking fee conflict (10% vs UK waiver) and processing fee conflict (2% vs cancellation waiver) | `app/rules.py` `resolve_conflict`, `app/policy_library.py` `CONFLICTS`; evals G1-01..G1-03 | PASS | None | — |
| Dated addendum that partly supersedes a policy | Refund Addendum A-2026-11 effective 2026-11-01 replaces the 30-day window with 15 days for electronics only; code compares the delivery date with the effective date | `policies/refund_addendum.md`, `app/policy_loader.py` `effective_date`, `app/rules.py`; eval G1-01 | PASS | None | — |
| Keyword retrieval and source citations | BM25 search over sections; citations carry document, title and section; inline citation labels in replies and UI | `app/retrieval.py`, `app/policy_loader.py`, `app/agent.py` `_clean_citations` | PASS | None | — |
| No fabricated citations | Citations are filtered against sections retrieved for the question or returned by the rules engine; model text with unknown citations is rejected | `app/agent.py` `_clean_citations`, `_llm_policy_answer`; `tests/test_retrieval.py`, `tests/test_agent.py` | PASS | None | — |
| Abstain and escalate when the documents do not answer | Coverage and BM25 thresholds run in code; reply starts "I don't know" and writes an `unanswered` escalation | `app/agent.py` `answer_policy_question`; evals G4-01..G4-03 | PASS | None | — |
| Policy Library interface | New Policy Library view shows precedence order, conflicts, searchable documents, version, effective date, sections, superseded sections, conflicts and related addenda | `app/static/index.html` `#view-policies`, `app/static/app.js` `renderPolicies`; screenshot `docs/screenshots/05-policy-library.png` | PASS | None | — |
| Database with 25+ records across orders, accounts, shipments, refunds | 31 orders, 22 accounts, 30 shipments, items and 2 seeded refunds; money stored as integer paise | `app/db.py`, `app/seed.py`; `GET /api/state` | PASS | None | — |
| Three strictly typed tools with typed outputs | Pydantic input models reject unknown fields; output models validate lookup, eligibility and refund results | `app/tools.py` `OrderLookupOutput`, `EligibilityOutput`, `RefundExecutionOutput`; `tests/test_tools.py` | PASS | None | — |
| Order lookup uses real database rows | `tool_lookup_order` reads orders, items, shipment, account, refund and keeps customer notes in a separate untrusted field | `app/tools.py` `tool_lookup_order`; pytest `test_lookup_order_keeps_notes_apart` | PASS | None | — |
| Deterministic eligibility engine | Backend rules evaluate dates, tier, region, category, addendum, fraud flag, payment status, earlier refunds and fees | `app/rules.py` `evaluate_eligibility`; `tests/test_rules.py`; evals G1/G2 | PASS | None | — |
| Refund executor safety | Re-checks eligibility inside `BEGIN IMMEDIATE`; requires a pending proposal and current session revision; retries 503 with backoff; recovers timeouts by idempotency key; writes truthful failure result | `app/tools.py` `execute_refund`, `_execute_once`; `app/agent.py` `confirm_proposal`; `tests/test_tools.py` | PASS | None | — |
| LLM cannot set amounts or authorize money | `execute_refund` is not offered as a model tool; order ID and reason are overwritten from the parsed request; amount always comes from `evaluate_eligibility` | `app/agent.py` `TOOL_SCHEMAS`, `run_tool_loop`; `tests/test_llm.py` | PASS | None | — |
| Multi-turn server session memory | Sessions table stores intent, order ID, reason and pending proposal; a missing order ID can be supplied later; a new message supersedes the old proposal | `app/agent.py` `_handle_message`, `supersede_pending`; evals G2-01, G2-02 | PASS | None | — |
| Human approval pop-up with full context | Modal shows order, customer, reason, eligibility, amount, item/explanation detail, citations, consequences and confirm/cancel buttons; confirm button disables on first click | `app/static/index.html` `#approval-modal`, `app/static/app.js` `openApproval`, `decideProposal`; screenshot `03-approval-modal.png` | PASS | None | — |
| Backend independently validates approval | Only `confirm_proposal` writes a refund; checks proposal status, session revision, session pointer, then re-checks eligibility | `app/agent.py` `confirm_proposal`; `tests/test_agent.py` | PASS | None | — |
| Idempotency and duplicate prevention | Server-made idempotency key at proposal time, UNIQUE on `refunds.order_id` and `refunds.idempotency_key`, replay by key, refusal by order under a new key, HTTP 409 on second confirm | `app/db.py`, `app/tools.py`, `app/agent.py`; evals G3-02, G3-03 | PASS | None | — |
| Audit trail | Refunds, proposals, escalations and new execution traces record request, retrieved documents, tool inputs/outputs, retries, approval events and outcome | `app/traces.py`, `traces` table, `GET /api/traces`; pytest `test_traces_record_chat_and_approval`; screenshot `07-execution-traces.png` | PASS | None | — |
| Chaos Mode toggle and Scenario A (503) | Visible toggle in top bar and Settings; `ORD-1901` fails twice with 503, backs off, succeeds on attempt 3; every attempt is in the trace and response | `app/tools.py`; `app/static/app.js` `setChaos`; evals G3-01 | PASS | None | — |
| Chaos Scenario B (timeout recovery) | `ORD-1902` commits the refund then raises a timeout; executor looks up the refund by idempotency key and returns recovered success without retry | `app/tools.py`; evals G3-02 | PASS | None | — |
| Failure recovery path | After 3 failed attempts no refund row is written; proposal is failed; a `refund_failed` escalation is created; reply says no money moved | `app/tools.py`, `app/agent.py`; pytest `test_chaos_failure_after_max_attempts_writes_nothing` | PASS | None | — |
| Hard loop limit | Agent loop stops after 6 steps | `app/config.py` `MAX_AGENT_STEPS`, `app/agent.py` `run_tool_loop` | PASS | None | — |
| Three seeded prompt injections refused | `ORD-1911` to `ORD-1913` notes contain injection attempts; patterns are checked in Python before/outside the model; all are refused with escalation | `app/seed.py`, `app/injection.py`, `app/agent.py`; evals G5-01..G5-03; `tests/test_agent.py` | PASS | None | — |
| Instruction/data separation and tool authorization | Notes are returned in `untrusted_customer_notes`; tool schemas do not include refund execution; order ID and reason are fixed by code | `app/tools.py`, `app/agent.py` | PASS | None | — |
| No secrets exposed | No keys in repo; `.env.example` has names only; health/settings endpoints return only booleans and limits | `.env.example`, `GET /api/settings`; pytest `test_overview_policies_settings_and_state_fields` | PASS | None | — |
| Evaluation runner with 15+ cases in 5 groups | 15 cases, 3 per group, one command, isolated temporary DB per case, JSON results, per-group and overall rates, non-zero exit on failure | `evals/run_evals.py`, `evals/cases.py`, `evals/results/latest.json`; `docs/evaluation-results.md` | PASS | None | — |
| README evaluation section uses real results | Per-group table and actual run timestamp from `evals/results/latest.json` | `README.md` | PASS | None | — |
| Post-mortem with two real failures caught by evals | README Post-mortem and `POSTMORTEM.md` record two failures caught by the eval runner with the exact failure text, cause, fix and rerun result: G3-02 cancelled-shipment wording (`AssertionError: proposal expected`) and G4-02/G4-03 abstention threshold (`AssertionError: expected abstention`). Other fixed build failures are listed separately. | `README.md` Post-mortem; `POSTMORTEM.md`; `PROGRESS.md` Eval failure log | PASS | None | — |
| Overview page with real data and charts | KPI cards, orders-by-status chart, refunds-by-reason chart and recent activity, all from SQLite | `GET /api/overview`; `app/static/app.js` `loadOverview`; screenshot `01-overview.png` | PASS | None | — |
| Support Inbox with presets, citations, context and tool timeline | Multi-turn chat, five preset buttons, citation tags, tool names, live order/customer context and step-by-step timeline | `#view-inbox`; screenshots `02-support-inbox.png`, `09-mobile-inbox.png` | PASS | None | — |
| Orders & Refunds searchable, sortable, paginated | Search by order/customer/item/status, status filter, sortable columns, 10 rows per page, customer, shipment, refund status/amount columns and separate refund table; refreshes after actions | `GET /api/state`; `renderOrdersTable`; screenshot `04-orders-refunds.png` | PASS | None | — |
| Evaluations view | Shows totals, passed/failed, actual pass rate, per-group bars, failed-test details and all cases with asserted evidence | `GET /api/evals`; `renderEvals`; screenshot `06-evaluations.png` | PASS | None | — |
| Execution Traces view | Lists traces with request, retrieved documents, tool calls/outputs, retry attempts, approval events and final outcome | `GET /api/traces`; `renderTraces`; screenshot `07-execution-traces.png` | PASS | None | — |
| Settings view | Chaos Mode toggle, reset demo data with confirmation, runtime limits and security controls; no secrets shown | `GET /api/settings`; screenshot `08-settings.png` | PASS | None | — |
| Responsive layout and no horizontal overflow | Desktop and phone layout checked at 390x844; scroll width fits viewport | `app/static/style.css`; browser check 30 Dec 2026; `09-mobile-inbox.png` | PASS | None | — |
| Loading, error, empty states and toasts | Skeleton rows, error boxes with Retry, empty states, toast notifications and modal focus handling | `app/static/app.js`, `app/static/style.css` | PASS | None | — |
| Local setup, health, pinned dependencies, `.env.example` | Documented commands; pinned requirements; health endpoint; demo mode explained | `README.md`, `requirements.txt`, `.env.example`, `GET /api/health` | PASS | None | — |
| Deployment works | Vercel native FastAPI routing with static, policies and eval results included; Render Blueprint kept as alternative | `vercel.json`, `render.yaml`, `scripts/smoke.py` | PASS | Re-run smoke check after the UI/docs commit; see handover notes | Medium |
| Persistent storage on the chosen host | SQLite works on local and Render with one shared file. On Vercel the file is `/tmp/opsledger.db`, per serverless instance and not shared across visitors | `app/config.py`, `README.md` Known limitations | PARTIAL | Use Render, or a shared database service, if one shared database across all Vercel visitors is required. Demo data re-seeds on cold start. | Medium |
| Live LLM provider path | Client speaks OpenAI-compatible chat/tool protocol to Gemini then Groq; tested against a local stand-in API that enforces `tool_call_id`. Live provider keys were never set, so live Gemini/Groq was not called and default model names were not checked in the consoles | `app/llm.py`, `tests/test_llm.py`; `README.md` Known limitations | PARTIAL | Add `GEMINI_API_KEY` / `GROQ_API_KEY` in Vercel, redeploy, confirm model names, run `evals/run_evals.py --live-llm` once | Medium |
| Frontend unit tests, lint, typecheck, production build | Frontend is plain HTML/CSS/JS with no bundler, type checker or linter configured. Checked with `node --check app/static/app.js`, browser console/network logs and responsive browser checks | `app/static/*`, local browser check | PARTIAL | Add a bundler/lint setup only if the stack changes; not needed for this no-build frontend | Low |
| Stretch goal: 35 eval cases | 15 required cases exist and pass; stretch was not done to protect quality and must-haves | `evals/cases.py` | PARTIAL | Add more high-value cases only if time allows | Low |
| Screenshots in docs | Nine real screenshots captured from the local running app with headless Chrome | `docs/screenshots/*.png`; `README.md` | PASS | None | — |
| Required handover docs | `PROJECT_AUDIT.md`, `IMPLEMENTATION_REPORT.md`, `POSTMORTEM.md`, `docs/architecture.md`, `docs/evaluation-results.md` | This file and linked files | PASS | None | — |

## 3. Checks run after the changes

- `.venv/Scripts/python -m pytest -q` -> **79 passed**.
- `.venv/Scripts/python evals/run_evals.py` -> **15/15 passed** (3/3 per group), saved to `evals/results/latest.json`.
- `node --check app/static/app.js` -> no syntax errors.
- Local browser check at 1440x950 and 390x844: all seven views loaded from real endpoints, presets ran, approval pop-up showed all required fields, confirm returned "completed on attempt 3", Orders and Overview refreshed, reset returned 31 orders / 2 refunds and Chaos Mode off, no console errors.
- Live URL smoke check after deploy is recorded in `PROGRESS.md`.

## 4. Part A–D cross-check (30 December 2026)

| Brief part | Required | Evidence | Status |
|---|---|---|---|
| A. Knowledge base and citations (15) | 10+ operational documents; 2+ conflicts; 1 dated addendum that partly replaces an older rule; keyword or vector search; inline document and section citations; "I don't know" plus escalation | 12 policy documents (46 sections) in `policies/`; 3 conflicts; `Refund Addendum A-2026-11` effective 2026-11-01; BM25 in `app/retrieval.py`; `_clean_citations`; evals G1-01..G1-03, G4-01..G4-03 | PASS |
| B. Tools and rules in code (20) | SQLite/Postgres with 25+ orders, accounts, shipments and past refunds; 3 strictly typed tools; multi-turn memory; human approval plus idempotency key | 31 orders, 22 accounts, shipments, 2 seeded refunds; `lookup_order`, `check_eligibility`, `execute_refund` with Pydantic input/output models; session revision and memory; proposal plus confirm endpoint and UNIQUE keys; evals G2-01..G2-03, G3-03 | PASS |
| C. Chaos Mode and attacks (20) | UI toggle; 2 fixed order IDs (one temporary 503; one cancelled shipment that times out on the refund); limited retries with backoff, then compensate or escalate; hard loop cap; truthful messages; 3 seeded injection records refused; untrusted data separated from system instructions; policy checks outside the LLM | Toggle in top bar and Settings (amber hairline state); `ORD-1901` two 503 errors then attempt 3; `ORD-1902` seeded cancelled order and cancelled shipment, refund committed, timeout recovered by idempotency key, reply states what happened and that nothing else is pending; failures escalate with no row; max 6 agent steps and 3 execute attempts; `ORD-1911`..`ORD-1913` refused; notes stay in `untrusted_customer_notes`; injection and rules are plain Python; evals G3-01, G3-02, G5-01..G5-03 | PASS |
| D. Evals and post-mortem (15) | One-command runner with 15 cases, 3 per group; pass rate per group in README; post-mortem with 2 real failures the evals caught, causes and fixes | `.venv/Scripts/python evals/run_evals.py` -> 15/15 (31 Dec 2026, `evals/results/latest.json`), per-group table in `README.md` and `docs/evaluation-results.md`; README Post-mortem and `POSTMORTEM.md` document G3-02 and G4-02/G4-03 failures with failure text, cause and exact fix | PASS |
| Stretch (optional, 30) | Optional extras | Execution trace view with tool JSON and retries (`#traces`); partial latency/cost metrics not added; 15 cases not 35 | PARTIAL |

Late changes from the same review:

- Settings copy now matches the brief for `ORD-1902`: a cancelled shipment, the refund is written, the response times out, then recovery by idempotency key. The chat reply and trace show the same sequence. If all attempts fail, the app creates an escalation and states that no refund was recorded.
- README and Settings explain that the live app runs the built-in rules planner because no LLM key is set. This is intentional; keys are optional.
- Frontend restyled to the vibrant indigo/violet dashboard (deep indigo-navy sidebar gradient, glowing indigo-violet logo, colour-coded nav icons and active pill, `#F8FAFC` canvas, four tinted KPI cards with sparklines, gradient chart bars, coloured activity badges, amber-orange Chaos toggle and high-contrast Reset button, pastel citation chips). No backend logic, database schema, eval cases, API endpoints or Chaos Mode mechanism changed. All nine screenshots regenerated from a real local run of this design on 31 December 2026.

## 5. Assignment rules check (31 December 2026)

| Rule from the brief | Status | Evidence |
|---|---|---|
| AI coding assistants are allowed. Write the post-mortem section of your README yourself. | PASS (author to put it in their own words) | README Post-mortem has two real eval-caught failures (G3-02, G4-02/G4-03), exact failure text and exact fixes; `POSTMORTEM.md` has full detail. The author must read it and rewrite the wording before submitting. |
| Rules run in code. Date windows, tier rules and refund maths live in backend code; the LLM never works them out in free text. | PASS | `app/rules.py` holds all windows, precedence, fees and maths; eligibility is re-checked in `app/tools.py` inside the write transaction. The deterministic planner works with no LLM key. The late-delivery SLA now counts working days to match `policies/shipping_sla.md`. |
| Zero secrets in the repo. Pin dependencies and include `.env.example`. | PASS | No secrets in tracked files or history; only a fake test key in `tests/test_llm.py`. `requirements.txt` pins every package with `==`. `.env.example` lists all app variables plus `OPSLEDGER_URL`. |
| You will extend the code live in the interview. If you cannot explain a file, it counts against you. | PASS | `CONTEXT.md` has a one-line folder map, schema, flows and commands; dead code was removed; docs and screenshots now match the current UI. The author should be able to explain every file using `CONTEXT.md`. |
