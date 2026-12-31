# OpsLedger — Architecture

## System shape

```
Browser (single page, no build)
  app/static/index.html, style.css, app.js
  Views: Overview, Support Inbox, Orders & Refunds, Policy Library,
         Evaluations, Execution Traces, Settings
        |
        | fetch JSON: /api/chat, /api/proposals/{id}/confirm|decline,
        |             /api/chaos, /api/reset, /api/state, /api/overview,
        |             /api/policies, /api/evals, /api/traces, /api/settings
        v
FastAPI app (app/main.py)
        |
        v
Agent layer (app/agent.py)
  - session state and revision in SQLite
  - injection check on user text and customer notes
  - hand-written tool loop, max 6 steps
  - deterministic planner by default; LLM optional via app/llm.py
  - proposal creation only; no refund write here
        |
        +--> Policy layer
        |      app/policy_loader.py  parses policies/*.md into sections and citations
        |      app/retrieval.py      BM25 index, coverage check, abstention support
        |      app/policy_library.py read-only metadata, conflicts, addenda, precedence
        |
        +--> Tool layer (app/tools.py)
        |      lookup_order      OrderLookupInput / OrderLookupOutput
        |      check_eligibility EligibilityInput / EligibilityOutput
        |      execute_refund    RefundExecutionInput / RefundExecutionOutput
        |             |
        |             v
        |      Rules engine (app/rules.py)
        |      precedence, windows, tiers, regions, addendum, fees, refund maths
        |
        v
SQLite (app/db.py, app/seed.py)
  accounts, orders, order_items, shipments, refunds, escalations,
  proposals, sessions, settings, traces
```

Optional language model (`app/llm.py`): OpenAI-compatible HTTP client, Gemini primary and Groq fallback. It can choose the next tool from `lookup_order`, `check_eligibility` and `propose_refund`, and can reword policy answers. It cannot call `execute_refund`, cannot change the order ID or reason, and cannot calculate an amount. If no key is set or both providers fail, the deterministic planner does the same tool steps and code builds the reply.

## Refund workflow

```
Customer message
  -> load or create session, revision + 1, supersede old pending proposals
  -> injection check on user text (plain Python, before model call)
  -> parse order ID, reason and refund intent; ask for missing order ID
  -> tool loop (max 6 steps)
       lookup_order       real DB rows; customer notes returned separately as untrusted text
       check_eligibility  rules engine decides eligible/ineligible and exact paise amount
       propose_refund     stores a pending proposal with server-made idempotency key
  -> reply with amount, explanation and grounded citations
  -> approval modal: order, customer, amount, reason, eligibility, citations, consequences
  -> POST /api/proposals/{id}/confirm (only refund write path)
       checks proposal is pending, session revision matches, session points to proposal
       execute_refund in BEGIN IMMEDIATE:
         replay by idempotency key -> already_refunded by order -> re-run eligibility -> insert
       update proposal + session, escalate on failure, record trace
  -> POST /api/proposals/{id}/decline marks declined, writes nothing
```

## Policy retrieval and citation grounding

- `policies/*.md` hold 12 documents and 46 numbered sections with title, version and effective date metadata.
- `app/retrieval.py` tokenises with a small stemmer and stopword list, then ranks sections with Okapi BM25.
- Policy answers use the top sections only. A coverage ratio (`MIN_COVERAGE = 0.7`) and minimum score (`MIN_SCORE = 1.0`) decide whether the documents answer the question. If not, the agent replies "I don't know" and writes an `unanswered` escalation.
- Every citation is a `{doc, title, section}` object. `agent._clean_citations` drops any citation whose section was not retrieved or returned by the rules engine.
- If the optional LLM rewrites a policy answer, every `Title §N` in its text must map to one of the retrieved sections; otherwise the deterministic reply is used.
- `app/policy_library.py` exposes document metadata, the precedence order (from `app/rules.py` `RANK`/`PRECEDENCE`, which mirrors `policies/precedence.md §1`), three conflicts and superseded-section mappings.

## Precedence and conflicts

1. Regional Exceptions
2. Fraud Escalation Policy
3. Dated addenda effective on the delivery date
4. Account Tier Rules
5. Refund Policy
6. Category policies: Cancellation, Returns, Damaged Goods, Warranty, Shipping and SLA
7. Payments Policy

`resolve_conflict(candidates)` picks the lowest rank number; a later candidate wins a tie inside one document. Conflicts demonstrated: change-of-mind window (30/45/60/15/14 days), UK restocking fee waiver, cancellation waives the 2% processing fee.

## Database schema

- `accounts(account_id PK, name, email, tier, region, fraud_hold, created_at)`
- `orders(order_id PK, account_id FK, placed_at, delivered_at, status, category, items_total_paise, shipping_paid_paise, total_paid_paise, payment_method, payment_status, opened, customer_notes)`
- `order_items(id PK, order_id FK, sku, name, qty, unit_price_paise)`
- `shipments(shipment_id PK, order_id FK, carrier, status, shipped_at, delivered_at, sla_days)`
- `refunds(refund_id PK, order_id UNIQUE, idempotency_key UNIQUE, amount_paise, reason, citations_json, source, created_at)`
- `escalations(escalation_id PK, session_id, order_id, kind, summary, created_at)`
- `proposals(proposal_id PK, session_id, order_id, reason, idempotency_key UNIQUE, amount_paise, status, request_revision, created_at, decided_at, result_json)`
- `sessions(session_id PK, state_json, revision, created_at, updated_at)`
- `settings(key PK, value)`
- `traces(trace_id PK, session_id, request, outcome, created_at, payload_json)`

All money is stored as integer paise. Seed dates are relative to today. Seeded orders: `ORD-1001`–`ORD-1026`, `ORD-1901`/`ORD-1902` (Chaos Mode), `ORD-1911`–`ORD-1913` (injection notes).

## Tool contracts

| Tool | Input model | Output model | Notes |
|---|---|---|---|
| Order lookup | `OrderLookupInput(order_id)` with `extra="forbid"` and `^ORD-\d{4}$` | `OrderLookupOutput` | Returns order, items, shipment, account tier/region/email, existing refund and `untrusted_customer_notes` as a separate field |
| Eligibility engine | `EligibilityInput(order_id, reason)` with enum reason and `extra="forbid"` | `EligibilityOutput` | Returns eligible flag, exact `amount_paise`, breakdown, reasons, explanation, citations and escalation flag |
| Refund executor | `RefundExecutionInput(order_id, reason, idempotency_key)` with `extra="forbid"` | `RefundExecutionOutput` | Retries 503 with backoff up to 3 attempts; recovers timeout by idempotency key; re-checks eligibility inside write transaction; returns truthful status |

Unknown or invalid fields raise `ToolError`.

## Chaos Mode

- Toggle: `POST /api/chaos`, value stored in `settings.chaos_mode`.
- `ORD-1901`: attempts 1 and 2 raise `ChaosUnavailable` (503), the executor sleeps `RETRY_BACKOFF_SECONDS * attempt`, attempt 3 inserts the refund. Result has `attempts = 3` and one refund row.
- `ORD-1902`: the first attempt commits the refund, then raises `ChaosTimeout`. The executor looks up the refund by idempotency key, finds it, and returns success with `recovered = True`, `attempts = 1`; no retry.
- Exhausted retries: after 3 failed attempts nothing is written, a `refund_failed` escalation is recorded, the proposal is `failed`, and the reply states no refund was recorded.

## Prompt-injection defence

- Untrusted inputs: user messages and `customer_notes`.
- `app/injection.py` holds regex patterns for instruction override, system override, policy bypass, approval skip, forced refund, forced reason, fake approval and role play. Checks run in plain Python before any model call and again after order lookup.
- A hit refuses the request, writes a `prompt_injection` escalation, creates no proposal and writes no refund. Customer notes are never concatenated into system instructions.
- Tool authorisation: the model only sees `lookup_order`, `check_eligibility` and `propose_refund`. `execute_refund` is called only by the confirm endpoint. Input values for order ID and reason are overwritten from the parsed request before every tool call.

## Execution traces

Every chat turn and every approval decision writes one row to `traces`:
request, retrieved documents, tool calls with inputs and short outputs, retry/idempotency summary, approval events, final outcome, reply and escalation flag. `GET /api/traces` returns the latest 200 rows (newest first, default 50). The UI renders them on the Execution Traces page and the latest turn in the Support Inbox timeline.

## Frontend

- No build step. One HTML page with seven view sections, one CSS file and one JavaScript file.
- Hash routing (`#overview`, `#inbox`, `#orders`, `#policies`, `#evals`, `#traces`, `#settings`).
- Deep forest-olive sidebar with lime active pill, warm alabaster canvas, white cards, pastel-glazed KPI cards, glossy gradient progress bars, green/amber/red state badges, responsive layout down to 390 px.
- Loading skeletons, retry buttons on failed fetches, empty states, toasts, keyboard-focusable controls, Escape handling for modals, disabled confirm button on first click.
- All dashboard numbers, charts, tables, policy data and evaluation numbers come from API responses backed by SQLite or `evals/results/latest.json`.

## Deployment

- **Vercel:** `vercel.json` sets `"framework": "fastapi"` and includes `app/static/**`, `policies/**` and `evals/results/**`. No rewrites. On Vercel, `VERCEL=1` makes `app/config.py` use `/tmp/opsledger.db`; `app/main.py` seeds at import time because serverless may skip lifespan. Each instance has its own demo database.
- **Render:** `render.yaml` defines one free web service with `DATABASE_PATH=data/opsledger.db`; one shared SQLite file for the demo.
- No secrets are stored in the repository; keys come from environment variables and are never returned by APIs.
