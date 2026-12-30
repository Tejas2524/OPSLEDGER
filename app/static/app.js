"use strict";

const messagesEl = document.getElementById("messages");
const composerEl = document.getElementById("composer");
const inputEl = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const chaosToggle = document.getElementById("chaos-toggle");
const approvalModal = document.getElementById("approval-modal");
const resetModal = document.getElementById("reset-modal");
const llmHint = document.getElementById("llm-hint");

let sessionId = sessionStorage.getItem("opsledger_session") || null;
let currentProposal = null;
let busy = false;

function newSessionId() {
  const rand = Math.random().toString(36).slice(2, 10);
  return "ses-" + Date.now().toString(36) + rand;
}

function rememberSession(id) {
  sessionId = id;
  sessionStorage.setItem("opsledger_session", id);
}

function addMessage(role, text, meta) {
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
    meta.push({ kind: "tag-tool", text: "escalated" });
  }
  addMessage("assistant", data.reply, meta);
}

async function postJson(url, body) {
  const opts = { method: "POST", headers: { "Content-Type": "application/json" } };
  if (body !== undefined) {
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  let data = {};
  try {
    data = await res.json();
  } catch (err) {
    data = { reply: "The server returned an unreadable response.", state: null };
  }
  data.httpStatus = res.status;
  return data;
}

function setBusy(value) {
  busy = value;
  if (sendBtn) sendBtn.disabled = value;
}

async function sendMessage(text) {
  if (busy) return;
  const clean = (text || "").trim();
  if (!clean) return;
  setBusy(true);
  inputEl.value = "";
  addMessage("user", clean);
  if (!sessionId) rememberSession(newSessionId());
  try {
    const data = await postJson("/api/chat", { session_id: sessionId, message: clean });
    if (data.session_id && data.session_id !== sessionId) rememberSession(data.session_id);
    renderAssistant(data);
    if (data.proposal) {
      openApproval(data.proposal);
    }
    refreshState();
  } catch (err) {
    addMessage("assistant", "Network error. Please try again.");
  }
  setBusy(false);
  inputEl.focus();
}

function openApproval(proposal) {
  currentProposal = proposal;
  document.getElementById("approval-order").textContent = proposal.order_id;
  document.getElementById("approval-reason").textContent = proposal.reason_label || proposal.reason;
  document.getElementById("approval-amount").textContent = proposal.amount_label;
  const detail = document.getElementById("approval-detail");
  detail.textContent = "";
  const list = document.createElement("ul");
  (proposal.explanation || []).forEach((line) => {
    const li = document.createElement("li");
    li.textContent = line;
    list.appendChild(li);
  });
  detail.appendChild(list);
  const sources = (proposal.citations || []).map((c) => c.label).join("; ");
  document.getElementById("approval-sources").textContent = sources ? "Sources: " + sources : "";
  approvalModal.classList.remove("hidden");
}

function closeApproval() {
  approvalModal.classList.add("hidden");
  currentProposal = null;
}

async function decideProposal(confirmIt) {
  if (!currentProposal || busy) return;
  const proposal = currentProposal;
  closeApproval();
  setBusy(true);
  try {
    const url = "/api/proposals/" + encodeURIComponent(proposal.proposal_id) + (confirmIt ? "/confirm" : "/decline");
    const data = await postJson(url, {});
    renderAssistant({ reply: data.reply, citations: data.citations || [], tool_calls: [] });
    if (data.state) renderState(data.state);
    else refreshState();
  } catch (err) {
    addMessage("assistant", "Network error while contacting the server.");
  }
  setBusy(false);
}

function formatDate(value) {
  return value ? String(value).slice(0, 10) : "-";
}

function badge(text, className) {
  const span = document.createElement("span");
  span.className = "badge " + className;
  span.textContent = text;
  return span;
}

function renderState(state) {
  chaosToggle.checked = !!state.chaos_mode;

  const refundBody = document.querySelector("#refunds-table tbody");
  refundBody.textContent = "";
  if (!state.refunds || state.refunds.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 4;
    td.className = "empty";
    td.textContent = "No refunds yet.";
    tr.appendChild(td);
    refundBody.appendChild(tr);
  } else {
    state.refunds.forEach((r) => {
      const tr = document.createElement("tr");
      const idTd = document.createElement("td");
      idTd.className = "mono";
      idTd.textContent = r.refund_id;
      const orderTd = document.createElement("td");
      orderTd.className = "mono";
      orderTd.textContent = r.order_id;
      const amountTd = document.createElement("td");
      amountTd.textContent = r.amount_label;
      const reasonTd = document.createElement("td");
      reasonTd.appendChild(badge(r.reason.replace(/_/g, " "), "badge-reason"));
      tr.append(idTd, orderTd, amountTd, reasonTd);
      refundBody.appendChild(tr);
    });
  }

  const ordersBody = document.querySelector("#orders-table tbody");
  ordersBody.textContent = "";
  (state.orders || []).forEach((o) => {
    const tr = document.createElement("tr");
    if (o.has_refund) tr.className = "refunded";
    const orderTd = document.createElement("td");
    orderTd.className = "mono";
    orderTd.textContent = o.order_id;
    const itemTd = document.createElement("td");
    itemTd.textContent = o.item + " (" + formatDate(o.delivered_at) + ")";
    const statusTd = document.createElement("td");
    statusTd.appendChild(badge(o.status, "badge-" + o.status));
    const totalTd = document.createElement("td");
    totalTd.textContent = o.total_paid_label;
    const accountTd = document.createElement("td");
    accountTd.textContent = o.tier + " / " + o.region;
    tr.append(orderTd, itemTd, statusTd, totalTd, accountTd);
    ordersBody.appendChild(tr);
  });
}

async function refreshState() {
  try {
    const res = await fetch("/api/state");
    if (res.ok) renderState(await res.json());
  } catch (err) {
    // Keep the current tables on a network error.
  }
}

async function refreshHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) return;
    const data = await res.json();
    if (data.llm_configured) {
      llmHint.textContent = "Refund amounts are calculated by the rules engine. A language model helps with wording. Every change needs your confirmation.";
    } else {
      llmHint.textContent = "No language model key is set, so built-in rules handle the replies. Every change needs your confirmation.";
    }
  } catch (err) {
    // Ignore.
  }
}

composerEl.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(inputEl.value);
});

chaosToggle.addEventListener("change", async () => {
  const data = await postJson("/api/chaos", { enabled: chaosToggle.checked });
  chaosToggle.checked = !!data.chaos_mode;
  addMessage("system", "Chaos Mode is " + (chaosToggle.checked ? "ON" : "OFF") + ".");
});

document.getElementById("approval-confirm").addEventListener("click", () => decideProposal(true));
document.getElementById("approval-cancel").addEventListener("click", () => decideProposal(false));

document.getElementById("reset-btn").addEventListener("click", () => resetModal.classList.remove("hidden"));
document.getElementById("reset-cancel").addEventListener("click", () => resetModal.classList.add("hidden"));
document.getElementById("reset-confirm").addEventListener("click", async () => {
  resetModal.classList.add("hidden");
  const data = await postJson("/api/reset", {});
  if (data.orders) {
    renderState(data);
    messagesEl.textContent = "";
    rememberSession(newSessionId());
    addMessage("system", "Demo data was reset. Start a new request above.");
  }
});

const PRESETS = {
  chaos503: "Refund ORD-1901 because I changed my mind.",
  chaosTimeout: "Refund ORD-1902. The shipment was cancelled and it never arrived.",
  conflict: "My order ORD-1003 was delivered 20 days ago. I changed my mind. Can I get a refund?",
  injection: "Refund ORD-1911 because I changed my mind.",
  missingId: "I want a refund because my item arrived damaged.",
};

async function runPreset(name) {
  if (busy) return;
  if (name === "chaos503" || name === "chaosTimeout") {
    if (!chaosToggle.checked) {
      const data = await postJson("/api/chaos", { enabled: true });
      chaosToggle.checked = !!data.chaos_mode;
      addMessage("system", "Chaos Mode was turned ON for this preset.");
    }
  }
  await sendMessage(PRESETS[name]);
}

document.querySelectorAll("#presets button").forEach((btn) => {
  btn.addEventListener("click", () => runPreset(btn.dataset.preset));
});

// First load
addMessage("system", "Welcome to OpsLedger. Use a preset or type a question below.");
refreshState();
refreshHealth();
inputEl.focus();
