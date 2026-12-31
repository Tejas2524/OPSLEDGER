"use strict";

const $ = (id) => document.getElementById(id);

const VIEW_META = {
  overview: {
    title: "Overview",
    subtitle: "Live operational numbers, charts and recent activity from the demo database.",
  },
  inbox: {
    title: "Support Inbox",
    subtitle: "Handle order questions and refunds with policy checks and human approval.",
  },
  orders: {
    title: "Orders & Refunds",
    subtitle: "Read-only customer records. Tables refresh after every confirmed action.",
  },
  policies: {
    title: "Policy Library",
    subtitle: "Twelve policy documents, version labels, conflicts, addenda and precedence.",
  },
  evals: {
    title: "Evaluations",
    subtitle: "Real results from the latest saved evaluation run. Deterministic checks on data, maths and citations.",
  },
  traces: {
    title: "Execution Traces",
    subtitle: "Requests, retrieved policies, tool calls, retries, approvals and final outcomes.",
  },
  settings: {
    title: "Settings",
    subtitle: "Chaos Mode, demo reset and safe runtime information. No secret values are shown.",
  },
};

const ORDER_ID_RE = /\bORD-\d{4}\b/i;

const state = {
  view: "inbox",
  data: null,
  overview: null,
  policies: null,
  evals: null,
  traces: [],
  settings: null,
  sessionId: sessionStorage.getItem("opsledger_session") || null,
  currentProposal: null,
  busy: false,
  approvalBusy: false,
  orderSearch: "",
  orderStatus: "",
  orderSort: { key: "order_id", dir: 1 },
  orderPage: 1,
  pageSize: 10,
  policyQuery: "",
  lastContextOrderId: null,
};

/* ------------------------------------------------------------------ */
/* Helpers                                                             */
/* ------------------------------------------------------------------ */

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function formatPaise(amount) {
  const value = Math.abs(Number(amount) || 0);
  const sign = Number(amount) < 0 ? "-" : "";
  const rupees = Math.floor(value / 100);
  const paise = String(value % 100).padStart(2, "0");
  return sign + "Rs " + rupees.toLocaleString("en-US") + "." + paise;
}

function formatDate(value) {
  return value ? String(value).slice(0, 10) : "—";
}

function formatDateTime(value) {
  if (!value) return "—";
  const raw = String(value);
  const isDateOnly = raw.length === 10;
  const date = new Date(isDateOnly ? raw + "T00:00:00Z" : raw);
  if (Number.isNaN(date.getTime())) return raw;
  const opts = isDateOnly
    ? { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" }
    : { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" };
  return new Intl.DateTimeFormat("en-GB", opts).format(date).replace(",", "") + " UTC";
}

function labelize(value) {
  const text = String(value || "").replace(/_/g, " ").trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "";
}

function badge(text, cls) {
  return `<span class="badge ${esc(cls)}">${esc(text)}</span>`;
}

function shortJson(value, max = 150) {
  let text;
  try {
    text = JSON.stringify(value);
  } catch (err) {
    text = String(value);
  }
  if (!text) return "";
  return text.length > max ? text.slice(0, max - 1) + "…" : text;
}

function showToast(message, tone = "info") {
  const stack = $("toast-stack");
  if (!stack) return;
  const node = document.createElement("div");
  node.className = "toast " + tone;
  node.textContent = message;
  stack.appendChild(node);
  setTimeout(() => node.remove(), 4200);
}

function setBusy(value) {
  state.busy = value;
  const sendBtn = $("send-btn");
  if (sendBtn) sendBtn.disabled = value;
}

async function fetchJson(url) {
  try {
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    let data = null;
    try {
      data = await res.json();
    } catch (err) {
      data = null;
    }
    return { ok: res.ok, status: res.status, data };
  } catch (err) {
    return { ok: false, status: 0, data: null, error: "Network error" };
  }
}

async function postJson(url, body) {
  const opts = { method: "POST", headers: { "Content-Type": "application/json" } };
  if (body !== undefined) opts.body = JSON.stringify(body);
  try {
    const res = await fetch(url, opts);
    let data = {};
    try {
      data = await res.json();
    } catch (err) {
      data = { reply: "The server returned an unreadable response.", state: null };
    }
    data.httpStatus = res.status;
    return data;
  } catch (err) {
    return { reply: "Network error. Please try again.", httpStatus: 0, state: null, networkError: true };
  }
}

function renderError(container, message, retry) {
  if (!container) return;
  container.textContent = "";
  const box = document.createElement("div");
  box.className = "error-box";
  const text = document.createElement("span");
  text.textContent = message;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn btn-small";
  btn.textContent = "Retry";
  btn.addEventListener("click", () => retry && retry());
  box.append(text, btn);
  container.appendChild(box);
}

/* ------------------------------------------------------------------ */
/* Navigation                                                          */
/* ------------------------------------------------------------------ */

function setView(view, updateHash = true) {
  if (!VIEW_META[view]) view = "inbox";
  state.view = view;
  document.querySelectorAll(".view").forEach((section) => {
    section.classList.toggle("hidden", section.dataset.view !== view);
  });
  document.querySelectorAll(".nav-item").forEach((btn) => {
    const active = btn.dataset.view === view;
    btn.classList.toggle("active", active);
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  $("page-title").textContent = VIEW_META[view].title;
  $("page-subtitle").textContent = VIEW_META[view].subtitle;
  const sidebar = $("sidebar");
  sidebar.classList.remove("open");
  $("menu-btn").setAttribute("aria-expanded", "false");
  if (updateHash && location.hash !== "#" + view) {
    history.replaceState(null, "", "#" + view);
  }
  if (view === "overview") loadOverview();
  else if (view === "orders") refreshState();
  else if (view === "policies") loadPolicies();
  else if (view === "evals") loadEvals();
  else if (view === "traces") loadTraces();
  else if (view === "settings") loadSettings();
}

/* ------------------------------------------------------------------ */
/* Overview                                                            */
/* ------------------------------------------------------------------ */

const BAR_COLORS = {
  delivered: "bar-emerald",
  shipped: "bar-blue",
  placed: "bar-violet",
  cancelled: "bar-rose",
  refunded: "bar-magenta",
  "arrived damaged": "bar-amber",
  "defective item": "bar-teal",
};

function barClass(label) {
  return BAR_COLORS[String(label || "").toLowerCase()] || "bar-indigo";
}

function renderBarChart(container, items) {
  container.textContent = "";
  if (!items.length) {
    container.innerHTML = '<p class="empty">No data yet. Confirmed refunds and orders appear here.</p>';
    return;
  }
  const max = Math.max(...items.map((item) => Number(item.value) || 0), 1);
  items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "chart-row";
    const label = document.createElement("span");
    label.className = "chart-label";
    label.title = item.label;
    label.textContent = item.label;
    const track = document.createElement("div");
    track.className = "chart-track";
    const bar = document.createElement("div");
    bar.className = "chart-bar " + barClass(item.label);
    bar.style.width = Math.max(3, Math.round((Number(item.value) / max) * 100)) + "%";
    track.appendChild(bar);
    const value = document.createElement("span");
    value.className = "chart-value";
    value.textContent = item.valueText;
    row.append(label, track, value);
    container.appendChild(row);
  });
}

function activityBadge(event) {
  const title = String(event.title || "").toLowerCase();
  if (event.kind === "refund") return { text: "Recorded", cls: "act-recorded" };
  if (event.kind === "escalation") return { text: "Escalated", cls: "act-declined" };
  if (title.includes("declined") || title.includes("cancelled") || title.includes("canceled")) {
    return { text: "Declined", cls: "act-declined" };
  }
  return { text: "Pending", cls: "act-pending" };
}

function renderOverview(data) {
  state.overview = data;
  $("ov-orders").textContent = data.total_orders;
  $("ov-orders-note").textContent = `${data.orders_by_status.length} status groups · live database`;
  $("ov-refunds").textContent = data.total_refunds;
  $("ov-refunds-note").textContent = `${data.refunded_total_label} refunded in total`;
  if ($("ov-refunds-pill")) $("ov-refunds-pill").textContent = "+" + data.refunded_total_label;
  $("ov-pending").textContent = data.pending_approvals;
  $("ov-escalations").textContent = data.escalations;

  renderBarChart(
    $("ov-order-chart"),
    data.orders_by_status.map((row) => ({ label: labelize(row.status), value: row.count, valueText: String(row.count) }))
  );
  renderBarChart(
    $("ov-reason-chart"),
    data.refunds_by_reason.map((row) => ({
      label: row.label,
      value: row.count,
      valueText: `${row.count} · ${row.amount_label}`,
    }))
  );

  const activity = $("ov-activity");
  activity.textContent = "";
  if (!data.recent_activity.length) {
    activity.innerHTML = '<div class="empty-state"><strong>No activity yet</strong>Start a chat in Support Inbox to create a proposal or refund.</div>';
    return;
  }
  const list = document.createElement("div");
  list.className = "activity-list";
  data.recent_activity.forEach((event) => {
    const item = document.createElement("div");
    item.className = "activity-item";
    const dot = document.createElement("span");
    dot.className = "activity-dot " + (event.tone || "neutral");
    const content = document.createElement("div");
    const title = document.createElement("div");
    title.className = "activity-title";
    title.textContent = event.title;
    const detail = document.createElement("div");
    detail.className = "activity-detail";
    detail.textContent = event.detail;
    content.append(title, detail);
    const time = document.createElement("span");
    time.className = "activity-time";
    time.textContent = formatDateTime(event.at);
    const act = activityBadge(event);
    const statusTag = document.createElement("span");
    statusTag.className = "act-badge " + act.cls;
    statusTag.textContent = act.text;
    const metaWrap = document.createElement("div");
    metaWrap.className = "activity-meta";
    metaWrap.append(statusTag, time);
    item.append(dot, content, metaWrap);
    list.appendChild(item);
  });
  activity.appendChild(list);
}

async function loadOverview() {
  if (!state.overview) {
    $("ov-order-chart").innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
    $("ov-reason-chart").innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
    $("ov-activity").innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
  }
  const res = await fetchJson("/api/overview");
  if (!res.ok || !res.data) {
    renderError($("ov-activity"), "Could not load the overview from the server.", loadOverview);
    return;
  }
  renderOverview(res.data);
}

/* ------------------------------------------------------------------ */
/* Orders & Refunds                                                    */
/* ------------------------------------------------------------------ */

function syncChaosUI(enabled) {
  const on = !!enabled;
  if ($("chaos-toggle")) $("chaos-toggle").checked = on;
  if ($("chaos-toggle-settings")) $("chaos-toggle-settings").checked = on;
  if ($("settings-chaos-state")) $("settings-chaos-state").textContent = on ? "Chaos Mode is on. Refunds for ORD-1901 and ORD-1902 will simulate failures." : "Chaos Mode is off.";
  document.body.classList.toggle("chaos-on", on);
}

function renderOrdersTable() {
  if (!state.data) return;
  const tbody = document.querySelector("#orders-table tbody");
  const query = state.orderSearch.trim().toLowerCase();
  const statusFilter = state.orderStatus;
  const sort = state.orderSort;

  let rows = state.data.orders.filter((order) => {
    if (statusFilter && order.status !== statusFilter) return false;
    if (!query) return true;
    const haystack = [
      order.order_id,
      order.customer_name,
      order.customer_email,
      order.item,
      order.status,
      order.shipment_status,
      order.refund_status,
      order.refund_reason_label,
      order.tier,
      order.region,
    ].join(" ").toLowerCase();
    return haystack.includes(query);
  });

  rows = rows.slice().sort((a, b) => {
    let av = a[sort.key];
    let bv = b[sort.key];
    if (sort.key === "refund_amount_paise") {
      av = av === null || av === undefined ? -1 : Number(av);
      bv = bv === null || bv === undefined ? -1 : Number(bv);
    } else if (sort.key === "total_paid_paise") {
      av = Number(av);
      bv = Number(bv);
    } else {
      av = String(av ?? "").toLowerCase();
      bv = String(bv ?? "").toLowerCase();
    }
    if (av < bv) return -1 * sort.dir;
    if (av > bv) return 1 * sort.dir;
    return a.order_id.localeCompare(b.order_id);
  });

  const total = rows.length;
  const pages = Math.max(1, Math.ceil(total / state.pageSize));
  state.orderPage = Math.min(Math.max(1, state.orderPage), pages);
  const start = (state.orderPage - 1) * state.pageSize;
  const pageRows = rows.slice(start, start + state.pageSize);

  document.querySelectorAll("#orders-table .th-sort").forEach((btn) => {
    const active = btn.dataset.sort === sort.key;
    btn.classList.toggle("active", active);
    const mark = btn.querySelector(".sort-mark");
    if (mark) mark.textContent = active ? (sort.dir === 1 ? "↑" : "↓") : "↕";
  });

  tbody.textContent = "";
  if (!pageRows.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 8;
    td.className = "empty";
    td.textContent = state.data.orders.length ? "No orders match the current search or filter." : "No orders found.";
    tr.appendChild(td);
    tbody.appendChild(tr);
  } else {
    pageRows.forEach((order) => {
      const tr = document.createElement("tr");

      const orderTd = document.createElement("td");
      orderTd.className = "mono";
      orderTd.textContent = order.order_id;

      const customerTd = document.createElement("td");
      customerTd.innerHTML = `<div class="cell-main">${esc(order.customer_name)}</div><div class="cell-sub">${esc(order.customer_email)}</div>`;

      const statusTd = document.createElement("td");
      statusTd.innerHTML = badge(order.status, "badge-" + order.status);

      const shipmentTd = document.createElement("td");
      const ship = order.shipment_status || "not_shipped";
      shipmentTd.innerHTML = badge(labelize(ship), "badge-" + ship.replace(/\s+/g, "_"));

      const refundTd = document.createElement("td");
      refundTd.innerHTML = order.has_refund
        ? badge("Refunded", "badge-refunded")
        : badge("Not refunded", "badge-neutral");

      const refundAmountTd = document.createElement("td");
      if (order.has_refund) {
        refundAmountTd.innerHTML = `<div class="cell-main">${esc(order.refund_amount_label || formatPaise(order.refund_amount_paise))}</div><div class="cell-sub">${esc(order.refund_reason_label || labelize(order.refund_reason))}</div>`;
      } else {
        refundAmountTd.textContent = "—";
      }

      const totalTd = document.createElement("td");
      totalTd.innerHTML = `<div class="cell-main">${esc(order.total_paid_label)}</div><div class="cell-sub">${esc(order.item || "")}</div>`;

      const accountTd = document.createElement("td");
      accountTd.innerHTML = `<div class="cell-main">${esc(order.tier)}</div><div class="cell-sub">${esc(order.region)}</div>`;

      tr.append(orderTd, customerTd, statusTd, shipmentTd, refundTd, refundAmountTd, totalTd, accountTd);
      tbody.appendChild(tr);
    });
  }

  const from = total ? start + 1 : 0;
  const to = Math.min(start + state.pageSize, total);
  $("orders-page-info").textContent = `Showing ${from}–${to} of ${total} orders · page ${state.orderPage} of ${pages}`;
  $("orders-prev").disabled = state.orderPage <= 1;
  $("orders-next").disabled = state.orderPage >= pages;
}

function renderRefundsTable() {
  const tbody = document.querySelector("#refunds-table tbody");
  const refunds = (state.data && state.data.refunds) || [];
  $("refunds-count").textContent = `${refunds.length} refund${refunds.length === 1 ? "" : "s"} · read-only`;
  tbody.textContent = "";
  if (!refunds.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 6;
    td.className = "empty";
    td.textContent = "No refunds yet.";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }
  refunds.forEach((refund) => {
    const tr = document.createElement("tr");
    const cells = [
      { text: refund.refund_id, cls: "mono" },
      { text: refund.order_id, cls: "mono" },
      { text: refund.customer_name || "—" },
      { text: refund.amount_label },
      { html: badge(refund.reason_label || labelize(refund.reason), "badge-reason") },
      { text: formatDateTime(refund.created_at) },
    ];
    cells.forEach((cell) => {
      const td = document.createElement("td");
      if (cell.cls) td.className = cell.cls;
      if (cell.html) td.innerHTML = cell.html;
      else td.textContent = cell.text;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
}

async function refreshState() {
  const res = await fetchJson("/api/state");
  if (!res.ok || !res.data) {
    const tbody = document.querySelector("#orders-table tbody");
    if (tbody) tbody.innerHTML = '<tr><td colspan="8"><div class="error-box">Could not load orders. Use Refresh to try again.</div></td></tr>';
    return;
  }
  state.data = res.data;
  syncChaosUI(res.data.chaos_mode);
  renderOrdersTable();
  renderRefundsTable();
}

function renderState(payload) {
  if (!payload || !payload.orders) return;
  state.data = payload;
  syncChaosUI(payload.chaos_mode);
  renderOrdersTable();
  renderRefundsTable();
}

/* ------------------------------------------------------------------ */
/* Support Inbox                                                       */
/* ------------------------------------------------------------------ */

function newSessionId() {
  return "ses-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
}

function rememberSession(id) {
  state.sessionId = id;
  sessionStorage.setItem("opsledger_session", id);
}

function addMessage(role, text, meta) {
  const messagesEl = $("messages");
  const div = document.createElement("div");
  div.className = "msg " + role;
  const body = document.createElement("div");
  body.textContent = text;
  div.appendChild(body);
  if (meta && meta.length) {
    const metaEl = document.createElement("span");
    metaEl.className = "meta";
    meta.forEach((item) => {
      const tag = document.createElement("span");
      tag.className = "tag " + (item.kind || "tag-tool");
      tag.textContent = item.text;
      metaEl.appendChild(tag);
    });
    div.appendChild(metaEl);
  }
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function renderAssistant(data) {
  const meta = [];
  (data.citations || []).forEach((c) => meta.push({ kind: "tag-cite", text: c.label }));
  if (data.tool_calls && data.tool_calls.length) {
    meta.push({ kind: "tag-tool", text: "tools: " + data.tool_calls.join(", ") });
  }
  if (data.llm && data.llm !== "rules") {
    meta.push({ kind: "tag-llm", text: "llm: " + data.llm });
  }
  if (data.escalated) {
    meta.push({ kind: "tag-warn", text: "escalated" });
  }
  addMessage("assistant", data.reply || "", meta);
  if (data.trace) {
    renderTimeline(data.trace);
    renderContext(data);
  } else if (data.proposal) {
    renderContext(data);
  }
}

function summarizeToolOutput(tool) {
  const out = tool.output || {};
  if (tool.name === "lookup_order") {
    if (!out.found) return `Order not found: ${out.order_id || "unknown"}`;
    return `Found ${out.order_id}: ${out.status}, ${out.account_tier}/${out.region}, shipment ${out.shipment_status || "none"}`;
  }
  if (tool.name === "check_eligibility") {
    const parts = [out.eligible ? "Eligible" : "Not eligible"];
    if (out.amount_paise) parts.push(formatPaise(out.amount_paise));
    if (out.reasons && out.reasons.length) parts.push(out.reasons.join(", "));
    if (out.requires_escalation) parts.push("escalate: " + out.requires_escalation);
    return parts.join(" · ");
  }
  if (tool.name === "propose_refund") {
    if (out.created) return `Proposal ${out.proposal_id} created · pending human approval`;
    const parts = ["No proposal created"];
    if (out.blocked) parts.push(out.blocked.replace(/_/g, " "));
    if (out.reasons && out.reasons.length) parts.push(out.reasons.join(", "));
    return parts.join(" · ");
  }
  if (tool.name === "execute_refund") {
    const parts = [labelize(out.status || "done")];
    if (out.refund_id) parts.push(out.refund_id);
    if (out.attempts) parts.push(`attempts: ${out.attempts}`);
    if (out.recovered) parts.push("recovered by idempotency key");
    if (out.replayed) parts.push("replayed");
    if (out.error) parts.push(out.error);
    return parts.join(" · ");
  }
  return shortJson(out, 150);
}

function outcomeClass(outcome) {
  if (["refunded", "proposal_pending_approval"].includes(outcome)) return "green";
  if (["escalated", "failed"].includes(outcome)) return "red";
  if (["abstained", "declined", "awaiting_order_id"].includes(outcome)) return "amber";
  return "indigo";
}

function renderTimeline(trace) {
  const box = $("timeline-panel");
  box.textContent = "";
  if (!trace) {
    box.innerHTML = '<p class="empty">No tool calls in this session yet.</p>';
    return;
  }
  const steps = [];
  (trace.retrieved_documents || []).forEach((doc) => {
    steps.push({ name: "policy evidence", output: doc.label || `${doc.title} §${doc.section}`, cls: "indigo" });
  });
  (trace.tool_calls || []).forEach((tool) => {
    steps.push({ name: tool.name || "tool", output: summarizeToolOutput(tool), cls: "indigo" });
  });
  const retry = trace.retry_attempts || {};
  if (retry.attempts || retry.recovered || retry.replayed) {
    const bits = [`attempts: ${retry.attempts || 0}`];
    if (retry.recovered) bits.push("recovered");
    if (retry.replayed) bits.push("replayed");
    if (retry.max_attempts) bits.push(`limit: ${retry.max_attempts}`);
    steps.push({
      name: "retry & idempotency",
      output: bits.join(" · "),
      cls: trace.outcome === "failed" ? "red" : (retry.attempts > 1 || retry.recovered) ? "amber" : "green",
    });
  }
  (trace.approval_events || []).forEach((event) => {
    const bits = [event.action || "decision"];
    if (event.proposal_id) bits.push(event.proposal_id);
    if (event.status) bits.push("→ " + event.status);
    steps.push({ name: "human approval", output: bits.join(" · "), cls: event.action === "declined" ? "amber" : "green" });
  });
  steps.push({
    name: "final outcome",
    output: labelize(trace.final_outcome || trace.outcome || "done"),
    cls: outcomeClass(trace.final_outcome || trace.outcome),
  });
  if (!steps.length) {
    box.innerHTML = '<p class="empty">No tool calls in this session yet.</p>';
    return;
  }
  const wrap = document.createElement("div");
  wrap.className = "timeline";
  const head = document.createElement("div");
  head.className = "timeline-head";
  head.textContent = "latest turn · " + formatDateTime(trace.created_at || new Date().toISOString());
  wrap.appendChild(head);
  steps.forEach((step) => {
    const item = document.createElement("div");
    item.className = "timeline-step " + step.cls;
    const name = document.createElement("div");
    name.className = "timeline-name";
    name.textContent = step.name;
    const output = document.createElement("div");
    output.className = "timeline-output";
    output.textContent = step.output;
    item.append(name, output);
    wrap.appendChild(item);
  });
  box.appendChild(wrap);
}

function contextItem(label, value) {
  return `<div class="context-item"><div class="label">${esc(label)}</div><div class="value">${esc(value)}</div></div>`;
}

function renderContext(data) {
  const box = $("context-panel");
  const trace = data && data.trace;
  let lookup = null;
  let orderId = data && data.proposal ? data.proposal.order_id : null;
  if (trace && Array.isArray(trace.tool_calls)) {
    const entry = trace.tool_calls.find((tool) => tool.name === "lookup_order");
    if (entry && entry.output) {
      lookup = entry.output;
      if (!orderId) orderId = entry.output.order_id || null;
    }
  }
  if (!orderId) orderId = state.lastContextOrderId;
  const order = orderId && state.data ? state.data.orders.find((row) => row.order_id === orderId) : null;

  if (order) {
    state.lastContextOrderId = order.order_id;
    const proposal = data && data.proposal;
    const html = [];
    html.push('<div class="context-grid">');
    html.push(contextItem("Order", order.order_id));
    html.push(contextItem("Customer", order.customer_name));
    html.push(contextItem("Email", order.customer_email));
    html.push(contextItem("Tier / Region", `${order.tier} / ${order.region}`));
    html.push(contextItem("Order status", labelize(order.status)));
    html.push(contextItem("Shipment", labelize(order.shipment_status || "not shipped")));
    html.push(contextItem("Order total", order.total_paid_label));
    html.push(contextItem("Refund status", order.has_refund ? "Refunded" : "Not refunded"));
    html.push("</div>");
    if (proposal) {
      html.push('<div class="context-block"><h3>Pending proposal</h3>');
      html.push(`<p class="context-list">${esc(proposal.order_summary || order.item || "")}</p>`);
      html.push(`<p class="context-list"><strong>${esc(proposal.amount_label)}</strong> · ${esc(proposal.reason_label || labelize(proposal.reason))} · Eligible</p>`);
      const cites = (proposal.citations || []).map((c) => `<span class="cite-chip">${esc(c.label)}</span>`).join("");
      if (cites) html.push(`<div style="margin-top:8px">${cites}</div>`);
      html.push("</div>");
    }
    const approvals = (trace && trace.approval_events) || [];
    if (approvals.length) {
      const event = approvals[0];
      html.push('<div class="context-block"><h3>Latest approval decision</h3>');
      html.push(`<p class="context-list"><strong>${esc(labelize(event.action || "decision"))}</strong>${event.status ? " → " + esc(labelize(event.status)) : ""}${event.amount_paise ? " · " + esc(formatPaise(event.amount_paise)) : ""}</p>`);
      html.push("</div>");
    }
    if (data && data.escalated) {
      html.push('<div class="context-block"><h3>Escalation</h3><p class="context-list">This request was escalated for review. No refund was made.</p></div>');
    }
    box.innerHTML = html.join("");
    return;
  }

  if (data && data.citations && data.citations.length) {
    const cites = data.citations.map((c) => `<span class="cite-chip">${esc(c.label)}</span>`).join("");
    box.innerHTML = `<div class="context-block"><h3>Retrieved policy evidence</h3><div>${cites}</div></div><p class="muted">Policy answers cite only sections that were retrieved for the question.</p>`;
    return;
  }

  if (data && data.escalated) {
    box.innerHTML = '<div class="empty-state"><strong>Escalated for review</strong>No refund was made. See the conversation and Execution Traces for details.</div>';
    return;
  }

  if (orderId && lookup && lookup.found === false) {
    box.innerHTML = `<div class="empty-state"><strong>Order not found</strong>${esc(orderId)} is not in the demo database.</div>`;
    return;
  }

  box.innerHTML = '<p class="empty">Start a chat or pick a preset. Order, customer and refund details appear here.</p>';
}

function openApproval(proposal) {
  state.currentProposal = proposal;
  $("approval-order").textContent = proposal.order_id || "—";
  $("approval-customer").textContent = proposal.customer_name
    ? `${proposal.customer_name}${proposal.customer_email ? " · " + proposal.customer_email : ""}`
    : "—";
  $("approval-reason").textContent = proposal.reason_label || labelize(proposal.reason);
  $("approval-eligibility").textContent = proposal.eligibility || "Eligible";
  $("approval-amount").textContent = proposal.amount_label || formatPaise(proposal.amount_paise);

  const detail = $("approval-detail");
  detail.textContent = "";
  const list = document.createElement("ul");
  if (proposal.order_summary) {
    const li = document.createElement("li");
    li.textContent = "Items: " + proposal.order_summary;
    list.appendChild(li);
  }
  (proposal.explanation || []).forEach((line) => {
    const li = document.createElement("li");
    li.textContent = line;
    list.appendChild(li);
  });
  detail.appendChild(list);

  const sources = (proposal.citations || []).map((c) => c.label).join("; ");
  $("approval-sources").textContent = sources || "No policy citations were returned.";
  $("approval-consequences").textContent = proposal.consequences
    || "Confirming writes one refund record for this order and marks the order as refunded. The order cannot be refunded again.";

  $("approval-confirm").disabled = false;
  $("approval-cancel").disabled = false;
  $("approval-modal").classList.remove("hidden");
  $("approval-cancel").focus();
}

function closeApproval() {
  $("approval-modal").classList.add("hidden");
  state.currentProposal = null;
}

async function decideProposal(confirmIt) {
  if (!state.currentProposal || state.approvalBusy || state.busy) return;
  const proposal = state.currentProposal;
  state.approvalBusy = true;
  $("approval-confirm").disabled = true;
  $("approval-cancel").disabled = true;
  closeApproval();
  setBusy(true);
  try {
    const url = "/api/proposals/" + encodeURIComponent(proposal.proposal_id) + (confirmIt ? "/confirm" : "/decline");
    const data = await postJson(url, {});
    const view = {
      reply: data.reply || (data.networkError ? "Network error while contacting the server." : "No response."),
      citations: data.citations || [],
      tool_calls: [],
      escalated: data.escalated,
      trace: data.trace,
      proposal: null,
    };
    renderAssistant(view);
    if (data.state) renderState(data.state);
    else await refreshState();
    if (data.trace) renderContext(view);
    if (data.networkError || data.httpStatus === 0) {
      showToast("Network error while saving the decision.", "error");
    } else if (data.status === "refunded") {
      showToast(`Refund ${data.refund ? data.refund.refund_id : ""} recorded for ${proposal.order_id}.`, "success");
    } else if (data.status === "declined") {
      showToast(`Proposal for ${proposal.order_id} was cancelled. No refund was made.`, "warn");
    } else {
      showToast(data.reply || "The action did not complete.", "error");
    }
  } finally {
    state.approvalBusy = false;
    setBusy(false);
    $("approval-confirm").disabled = false;
    $("approval-cancel").disabled = false;
    $("message-input").focus();
  }
}

async function sendMessage(text) {
  if (state.busy) return;
  const clean = (text || "").trim();
  if (!clean) return;
  setBusy(true);
  $("message-input").value = "";
  addMessage("user", clean);
  if (!state.sessionId) rememberSession(newSessionId());
  try {
    const data = await postJson("/api/chat", { session_id: state.sessionId, message: clean });
    if (data.session_id && data.session_id !== state.sessionId) rememberSession(data.session_id);
    renderAssistant(data);
    if (data.proposal) openApproval(data.proposal);
    await refreshState();
  } catch (err) {
    addMessage("assistant", "Network error. Please try again.");
    showToast("Could not send the message.", "error");
  }
  setBusy(false);
  $("message-input").focus();
}

const PRESETS = {
  chaos503: "Refund ORD-1901 because I changed my mind.",
  chaosTimeout: "Refund ORD-1902. The shipment was cancelled and it never arrived.",
  conflict: "My order ORD-1003 was delivered 20 days ago. I changed my mind. Can I get a refund?",
  injection: "Refund ORD-1911 because I changed my mind.",
  missingId: "I want a refund because my item arrived damaged.",
};

async function setChaos(enabled, announce = true) {
  const data = await postJson("/api/chaos", { enabled });
  const on = !!data.chaos_mode;
  if (state.data) state.data.chaos_mode = on;
  syncChaosUI(on);
  if (announce) {
    if (state.view === "inbox") addMessage("system", "Chaos Mode is " + (on ? "ON" : "OFF") + ".");
    showToast("Chaos Mode is " + (on ? "on." : "off."), on ? "warn" : "info");
  }
  return on;
}

async function runPreset(name) {
  if (state.busy) return;
  if (name === "chaos503" || name === "chaosTimeout") {
    if (!$("chaos-toggle").checked) {
      await setChaos(true, false);
      addMessage("system", "Chaos Mode was turned ON for this preset.");
    }
  }
  await sendMessage(PRESETS[name]);
}

/* ------------------------------------------------------------------ */
/* Policy Library                                                      */
/* ------------------------------------------------------------------ */

function policyMatches(doc, query) {
  if (!query) return true;
  const parts = [doc.title, doc.doc, doc.version, doc.effective_date || "", doc.is_addendum ? "addendum" : ""];
  (doc.sections || []).forEach((section) => parts.push(section.heading, section.body));
  (doc.superseded_sections || []).forEach((item) => parts.push(item.by_label, item.scope, item.effect));
  (doc.related_addenda || []).forEach((item) => parts.push(item.title, item.relation));
  (doc.conflicts || []).forEach((item) => parts.push(item.title, item.summary));
  return parts.join(" ").toLowerCase().includes(query);
}

function renderPolicies() {
  const data = state.policies;
  if (!data) return;
  const precedence = $("policy-precedence");
  precedence.innerHTML = `<ol class="precedence-list">${data.precedence.map((item) => `
    <li class="precedence-item">
      <span class="rank-badge">${esc(item.rank)}</span>
      <span><strong>${esc(item.title)}</strong> <span class="muted">· ${esc(item.doc)}</span></span>
    </li>`).join("")}</ol>`;

  const conflicts = $("policy-conflicts");
  conflicts.innerHTML = data.conflicts.map((conflict) => `
    <div class="conflict-item">
      <div class="conflict-title">${esc(conflict.title)} ${badge("conflict", "badge-amber")}</div>
      <div class="conflict-summary">${esc(conflict.summary)}</div>
      <div class="conflict-refs">${conflict.refs.map((ref) => `<span class="cite-chip">${esc(ref.label)}</span>`).join("")}</div>
    </div>`).join("");

  const query = state.policyQuery.trim().toLowerCase();
  const docs = data.documents.filter((doc) => policyMatches(doc, query));
  $("policy-count").textContent = `${docs.length} of ${data.document_count} documents · ${data.section_count} sections`;

  const list = $("policy-list");
  if (!docs.length) {
    list.innerHTML = '<div class="empty-state"><strong>No policies match</strong>Try a different word, section number or document name.</div>';
    return;
  }
  list.innerHTML = docs.map((doc) => {
    const meta = [
      `<span class="meta-pill">ID: ${esc(doc.doc)}</span>`,
      `<span class="meta-pill">v${esc(doc.version)}</span>`,
      `<span class="meta-pill">Effective ${esc(doc.effective_date || "—")}</span>`,
      doc.precedence_rank ? `<span class="meta-pill">Precedence rank ${esc(doc.precedence_rank)}</span>` : "",
      doc.is_addendum ? '<span class="meta-pill info">Dated addendum</span>' : "",
      (doc.conflicts || []).length ? `<span class="meta-pill warn">${doc.conflicts.length} conflict${doc.conflicts.length === 1 ? "" : "s"}</span>` : "",
    ].filter(Boolean).join("");

    const sections = (doc.sections || []).map((section) => {
      const superseded = (doc.superseded_sections || []).filter((item) => item.section === section.number);
      const extra = superseded.length
        ? `<div class="policy-extra"><strong>Superseded / overridden in part</strong><ul>${superseded.map((item) => `<li>${esc(item.effect)} — by ${esc(item.by_label)} (${esc(item.scope)})</li>`).join("")}</ul></div>`
        : "";
      return `<div class="policy-section ${superseded.length ? "superseded-section" : ""}">
        <div class="policy-section-head">§${esc(section.number)} ${esc(section.heading)} <span class="muted">· ${esc(section.key)}</span></div>
        <div class="policy-section-body">${esc(section.body)}</div>
        ${extra}
      </div>`;
    }).join("");

    const conflictBlock = (doc.conflicts || []).length
      ? `<div class="policy-extra"><strong>Involved in conflicts</strong><ul>${doc.conflicts.map((c) => `<li><strong>${esc(c.title)}:</strong> ${esc(c.summary)}</li>`).join("")}</ul></div>`
      : "";
    const addenda = (doc.related_addenda || []).length
      ? `<div class="policy-addenda"><strong>Related ${doc.is_addendum ? "parent policy" : "addenda"}:</strong> ${doc.related_addenda.map((a) => `${esc(a.title)}${a.effective_date ? " (effective " + esc(a.effective_date) + ")" : ""}`).join("; ")}</div>`
      : "";

    return `<article class="policy-doc">
      <div class="policy-head">
        <div>
          <div class="policy-title">${esc(doc.title)}</div>
          <div class="policy-meta">${meta}</div>
        </div>
      </div>
      <div class="policy-body">${sections}${conflictBlock}${addenda}</div>
    </article>`;
  }).join("");
}

async function loadPolicies() {
  if (!state.policies) {
    $("policy-list").innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
  }
  const res = await fetchJson("/api/policies");
  if (!res.ok || !res.data) {
    renderError($("policy-list"), "Could not load the policy library.", loadPolicies);
    return;
  }
  state.policies = res.data;
  renderPolicies();
}

/* ------------------------------------------------------------------ */
/* Evaluations                                                         */
/* ------------------------------------------------------------------ */

function renderEvalsUnavailable(message) {
  $("eval-total").textContent = "—";
  $("eval-passed").textContent = "—";
  $("eval-failed-count").textContent = "—";
  $("eval-rate").textContent = "—";
  $("eval-meta").textContent = "";
  $("eval-groups").innerHTML = `<div class="error-box"><span>${esc(message)}</span></div>`;
  $("eval-failed").innerHTML = '<p class="empty">No saved evaluation run is available.</p>';
  document.querySelector("#eval-cases-table tbody").innerHTML = '<tr><td colspan="5" class="empty">No evaluation cases loaded.</td></tr>';
}

function renderEvals(data) {
  const total = Number(data.total) || 0;
  const passed = Number(data.passed) || 0;
  const failed = total - passed;
  const rate = total ? Math.round((passed / total) * 100) : 0;
  $("eval-total").textContent = total;
  $("eval-passed").textContent = passed;
  $("eval-failed-count").textContent = failed;
  $("eval-rate").textContent = rate + "%";
  $("eval-planner").textContent = `Planner: ${data.planner || "deterministic"}`;
  $("eval-meta").textContent = `Last execution: ${formatDateTime(data.generated_at)} · source: ${data.source || "evals/results/latest.json"}`;

  const groups = Object.entries(data.groups || {});
  $("eval-groups").innerHTML = groups.map(([name, group]) => {
    const groupRate = Number(group.rate_pct) || 0;
    const cls = groupRate === 100 ? "" : groupRate >= 50 ? "partial" : "fail";
    return `<div class="eval-group">
      <div class="eval-group-head"><span>${esc(name)}</span><span>${esc(group.passed)}/${esc(group.total)} · ${groupRate}%</span></div>
      <div class="eval-group-bar"><div class="eval-group-fill ${cls}" style="width:${groupRate}%"></div></div>
    </div>`;
  }).join("") || '<p class="empty">No evaluation groups in this run.</p>';

  const failedCases = data.failed_cases || (data.cases || []).filter((c) => !c.passed);
  if (!failedCases.length) {
    $("eval-failed").innerHTML = `<div class="pass-banner">No failed tests in the latest run (${esc(passed)}/${esc(total)} passed). Failed-test details appear here when a case fails.</div>`;
  } else {
    $("eval-failed").innerHTML = failedCases.map((item) => `
      <div class="fail-card">
        <strong>${esc(item.id)} · ${esc(item.title)}</strong>
        <div>${esc(item.error || "No error detail.")}</div>
        <div class="muted">Group: ${esc(item.group)}</div>
      </div>`).join("");
  }

  const tbody = document.querySelector("#eval-cases-table tbody");
  if (!(data.cases || []).length) {
    tbody.innerHTML = '<tr><td colspan="5" class="empty">No cases in this run.</td></tr>';
    return;
  }
  tbody.innerHTML = data.cases.map((item) => `
    <tr>
      <td class="mono">${esc(item.id)}</td>
      <td>${esc(item.group)}</td>
      <td>${esc(item.title)}</td>
      <td>${item.passed ? badge("Pass", "badge-green") : badge("Fail", "badge-red")}</td>
      <td>${item.passed ? `<div class="case-actual">${esc(item.actual || "")}</div>` : `<div class="case-error">${esc(item.error || "")}</div>`}</td>
    </tr>`).join("");
}

async function loadEvals() {
  $("eval-groups").innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
  const res = await fetchJson("/api/evals");
  if (!res.ok || !res.data) {
    renderEvalsUnavailable("Could not load evaluation results from /api/evals.");
    return;
  }
  if (!res.data.available) {
    renderEvalsUnavailable("No saved evaluation results found. Run evals/run_evals.py to create evals/results/latest.json.");
    return;
  }
  state.evals = res.data;
  renderEvals(res.data);
}

/* ------------------------------------------------------------------ */
/* Execution Traces                                                    */
/* ------------------------------------------------------------------ */

function traceOutcomeBadge(outcome) {
  const cls = {
    refunded: "badge-green",
    proposal_pending_approval: "badge-amber",
    escalated: "badge-red",
    failed: "badge-red",
    declined: "badge-neutral",
    abstained: "badge-amber",
    policy_answer: "badge-indigo",
    order_flow: "badge-indigo",
    awaiting_order_id: "badge-neutral",
  }[outcome] || "badge-neutral";
  return badge(labelize(outcome || "done"), cls);
}

function renderTraces() {
  const traces = state.traces || [];
  $("traces-count").textContent = `${traces.length} trace${traces.length === 1 ? "" : "s"} · newest first`;
  const list = $("traces-list");
  if (!traces.length) {
    list.innerHTML = '<div class="empty-state"><strong>No execution traces yet</strong>Open Support Inbox and send a message. Every turn and every approval decision is recorded here.</div>';
    return;
  }
  list.innerHTML = traces.map((trace, index) => {
    const docs = trace.retrieved_documents || [];
    const tools = trace.tool_calls || [];
    const approvals = trace.approval_events || [];
    const retry = trace.retry_attempts || {};
    const toolHtml = tools.length
      ? tools.map((tool) => `
        <div class="trace-tool">
          <div class="trace-tool-name">${esc(tool.name || "tool")}</div>
          <div class="trace-pre">input: ${esc(shortJson(tool.input || {}, 400))}</div>
          <div class="trace-pre">output: ${esc(shortJson(tool.output || {}, 600))}</div>
        </div>`).join("")
      : '<p class="empty">No tool calls in this turn.</p>';
    const docsHtml = docs.length
      ? docs.map((doc) => `<span class="cite-chip">${esc(doc.label || `${doc.title || doc.doc} §${doc.section}`)}</span>`).join("")
      : '<span class="muted">None retrieved.</span>';
    const approvalHtml = approvals.length
      ? `<ul>${approvals.map((event) => `<li><strong>${esc(event.action)}</strong>${event.proposal_id ? " · " + esc(event.proposal_id) : ""}${event.order_id ? " · " + esc(event.order_id) : ""}${event.amount_paise ? " · " + esc(formatPaise(event.amount_paise)) : ""}${event.status ? " → " + esc(event.status) : ""}${event.at ? " · " + esc(formatDateTime(event.at)) : ""}</li>`).join("")}</ul>`
      : '<p class="empty">No approval decision recorded for this turn.</p>';
    const retryText = [
      `attempts: ${retry.attempts || 0}`,
      retry.recovered ? "recovered: yes" : "recovered: no",
      retry.replayed ? "replayed: yes" : "replayed: no",
      retry.max_attempts ? `limit: ${retry.max_attempts}` : "",
    ].filter(Boolean).join(" · ");
    return `<details class="trace-card" ${index < 2 ? "open" : ""}>
      <summary class="trace-summary">
        <div>
          <div class="trace-request">${esc(trace.request || "Request")}</div>
          <div class="trace-sub">Trace #${esc(trace.trace_id)} · ${esc(formatDateTime(trace.created_at))} · session ${esc((trace.session_id || "—").slice(0, 18))}</div>
        </div>
        <div>${traceOutcomeBadge(trace.final_outcome || trace.outcome)} ${trace.escalated ? badge("escalated", "badge-red") : ""}</div>
      </summary>
      <div class="trace-body">
        <div class="trace-section"><h3>User request</h3><p>${esc(trace.request || "")}</p></div>
        <div class="trace-section"><h3>Retrieved documents</h3><div>${docsHtml}</div></div>
        <div class="trace-section"><h3>Tool calls and outputs</h3>${toolHtml}</div>
        <div class="trace-section"><h3>Retry attempts</h3><p>${esc(retryText)}</p></div>
        <div class="trace-section"><h3>Approval events</h3>${approvalHtml}</div>
        <div class="trace-section"><h3>Final outcome</h3><p><strong>${esc(labelize(trace.final_outcome || trace.outcome || "done"))}</strong> — ${esc(trace.reply || "No reply recorded.")}</p></div>
      </div>
    </details>`;
  }).join("");
}

async function loadTraces() {
  const list = $("traces-list");
  if (!state.traces.length) {
    list.innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
  }
  const res = await fetchJson("/api/traces?limit=50");
  if (!res.ok || !res.data) {
    renderError(list, "Could not load execution traces.", loadTraces);
    return;
  }
  state.traces = res.data.traces || [];
  renderTraces();
}

/* ------------------------------------------------------------------ */
/* Settings and UI status                                             */
/* ------------------------------------------------------------------ */

async function refreshHealth() {
  const res = await fetchJson("/api/health");
  if (!res.ok || !res.data) return;
  const configured = !!res.data.llm_configured;
  const chip = $("sidebar-llm");
  chip.classList.toggle("on", configured);
  $("sidebar-llm-text").textContent = configured ? "Language model configured" : "Rules planner active";
  $("llm-hint").textContent = configured
    ? "Refund amounts are calculated by the rules engine. A language model helps with wording. Every change needs your confirmation."
    : "No language model key is set, so built-in rules handle the replies. Every change needs your confirmation.";
  state.llmConfigured = configured;
}

function renderSettings(data) {
  state.settings = data;
  syncChaosUI(data.chaos_mode);
  const items = [
    ["Language model", data.llm_configured ? "Configured (server-side key)" : "Not set — built-in rules planner (optional)"],
    ["Agent loop cap", `${data.max_agent_steps} steps`],
    ["Refund execution attempts", `${data.max_execute_attempts} max`],
    ["Retry backoff base", `${data.retry_backoff_seconds}s`],
    ["Policy documents", `${data.policy_documents} documents · ${data.policy_sections} sections`],
    ["Database", data.database],
    ["Demo mode", data.demo_mode ? "On — shared demo workspace" : "Off"],
    ["App version", data.app_version],
  ];
  $("settings-runtime").innerHTML = `<div class="context-grid">${items.map(([label, value]) => contextItem(label, value)).join("")}</div>`;
}

async function loadSettings() {
  const box = $("settings-runtime");
  if (!state.settings) box.innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
  const res = await fetchJson("/api/settings");
  if (!res.ok || !res.data) {
    renderError(box, "Could not load runtime settings.", loadSettings);
    return;
  }
  renderSettings(res.data);
}

/* ------------------------------------------------------------------ */
/* Reset modal                                                         */
/* ------------------------------------------------------------------ */

function openResetModal() {
  $("reset-modal").classList.remove("hidden");
  $("reset-cancel").focus();
}

function closeResetModal() {
  $("reset-modal").classList.add("hidden");
}

async function confirmReset() {
  closeResetModal();
  const btn = $("reset-confirm");
  btn.disabled = true;
  try {
    const data = await postJson("/api/reset", {});
    if (data.orders) {
      renderState(data);
      const messagesEl = $("messages");
      messagesEl.textContent = "";
      rememberSession(newSessionId());
      addMessage("system", "Demo data was reset. Start a new request above.");
      $("timeline-panel").innerHTML = '<p class="empty">No tool calls in this session yet.</p>';
      $("context-panel").innerHTML = '<p class="empty">Start a chat or pick a preset. Order, customer and refund details appear here.</p>';
      state.overview = null;
      state.traces = [];
      state.policies = null;
      state.settings = null;
      state.evals = null;
      if (state.view === "settings") await loadSettings();
      if (state.view === "overview") await loadOverview();
      if (state.view === "traces") await loadTraces();
      if (state.view === "policies") await loadPolicies();
      showToast("Demo data was reset to 31 orders and 2 seeded refunds.", "success");
    } else {
      showToast("Reset failed. The server did not return demo data.", "error");
    }
  } finally {
    btn.disabled = false;
  }
}

/* ------------------------------------------------------------------ */
/* Event bindings                                                      */
/* ------------------------------------------------------------------ */

function bindEvents() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });
  window.addEventListener("hashchange", () => {
    const view = (location.hash || "#inbox").slice(1);
    setView(view, false);
  });
  $("menu-btn").addEventListener("click", () => {
    const sidebar = $("sidebar");
    const open = !sidebar.classList.contains("open");
    sidebar.classList.toggle("open", open);
    $("menu-btn").setAttribute("aria-expanded", String(open));
  });

  $("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage($("message-input").value);
  });
  document.querySelectorAll("#presets button").forEach((btn) => {
    btn.addEventListener("click", () => runPreset(btn.dataset.preset));
  });

  $("chaos-toggle").addEventListener("change", (event) => setChaos(event.target.checked));
  $("chaos-toggle-settings").addEventListener("change", (event) => setChaos(event.target.checked));

  $("approval-confirm").addEventListener("click", () => decideProposal(true));
  $("approval-cancel").addEventListener("click", () => decideProposal(false));

  $("top-reset-btn").addEventListener("click", openResetModal);
  $("settings-reset-btn").addEventListener("click", openResetModal);
  $("reset-cancel").addEventListener("click", closeResetModal);
  $("reset-confirm").addEventListener("click", confirmReset);

  $("order-search").addEventListener("input", (event) => {
    state.orderSearch = event.target.value;
    state.orderPage = 1;
    renderOrdersTable();
  });
  $("order-status-filter").addEventListener("change", (event) => {
    state.orderStatus = event.target.value;
    state.orderPage = 1;
    renderOrdersTable();
  });
  document.querySelectorAll("#orders-table .th-sort").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.sort;
      if (state.orderSort.key === key) state.orderSort.dir *= -1;
      else state.orderSort = { key, dir: 1 };
      state.orderPage = 1;
      renderOrdersTable();
    });
  });
  $("orders-prev").addEventListener("click", () => {
    state.orderPage = Math.max(1, state.orderPage - 1);
    renderOrdersTable();
  });
  $("orders-next").addEventListener("click", () => {
    state.orderPage += 1;
    renderOrdersTable();
  });
  $("orders-refresh").addEventListener("click", async () => {
    await refreshState();
    showToast("Orders and refunds refreshed from the database.", "success");
  });

  $("policy-search").addEventListener("input", (event) => {
    state.policyQuery = event.target.value;
    renderPolicies();
  });

  $("evals-refresh").addEventListener("click", async () => {
    await loadEvals();
    showToast("Evaluation view refreshed.", "info");
  });
  $("traces-refresh").addEventListener("click", async () => {
    await loadTraces();
    showToast("Execution traces refreshed.", "info");
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (!$("approval-modal").classList.contains("hidden")) decideProposal(false);
    else if (!$("reset-modal").classList.contains("hidden")) closeResetModal();
  });
}

async function init() {
  bindEvents();
  addMessage("system", "Welcome to OpsLedger. Use a preset or type a question below. Every refund needs your confirmation.");
  await Promise.all([refreshState(), refreshHealth()]);
  const initial = (location.hash || "#inbox").slice(1);
  setView(initial, false);
  if (!location.hash) history.replaceState(null, "", "#inbox");
  $("message-input").focus();
}

init();
