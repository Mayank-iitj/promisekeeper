/* Promise Keeper — Real-Time Live SPA Client (zero mock data, smooth transitions) */

const state = {
  tab: "chats",
  bucket: "all",
  selectedChatId: null,
  chats: [],
  clockMode: "realtime",
};

const PAGE_TITLES = {
  chats: ["Live Chats & Extraction", "Real-time support chats scanned by Gemini with verbatim quote verification."],
  board: ["Promise Board", "Every tracked commitment from Open to Kept, Broken, Unverifiable, or Needs Review."],
  records: ["Source Records", "Real refund, shipment, and callback records powering code-only verification."],
  queue: ["Approval Queue", "Human-in-the-loop gate: no outbound customer message is ever sent automatically."],
  quality: ["Quality & Traces", "Live claim-guard verification, automated evaluation scores, and span traces."],
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function fmtDt(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return (
    d.toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }) + " IST"
  );
}

function formatLiveIstNow() {
  return (
    new Date().toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      weekday: "short",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }) + " IST"
  );
}

function startLiveClockTicker() {
  const tick = () => {
    if (state.clockMode === "realtime") {
      const label = formatLiveIstNow();
      document.getElementById("headerClockText").textContent = `LIVE IST · ${label}`;
      document.getElementById("sidebarClock").textContent = label;
    }
  };
  tick();
  setInterval(tick, 1000);
}

function statusGlyph(status) {
  const s = String(status || "").toLowerCase();
  if (["kept", "approved", "edited", "notified", "pass", "passed", "ok", "success", "dispatched", "completed"].includes(s)) {
    return `<svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M2.5 8.5L6.2 12L13.5 4"/></svg>`;
  }
  if (["broken", "failed", "rejected", "blocked", "escalated", "error", "missed"].includes(s)) {
    return `<svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M3.5 3.5L12.5 12.5M12.5 3.5L3.5 12.5"/></svg>`;
  }
  if (["needs_review", "unverifiable", "awaiting_approval", "pending", "processing", "missing"].includes(s)) {
    return `<svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.1" aria-hidden="true"><circle cx="8" cy="8" r="5.5"/><path d="M8 5v3.5"/></svg>`;
  }
  return `<svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="8" cy="8" r="4.5"/></svg>`;
}

function pill(status) {
  const s = String(status || "").toLowerCase();
  let cls = "pill-outline";
  if (["kept", "approved", "edited", "notified", "pass", "passed", "ok", "success", "dispatched", "completed"].includes(s)) {
    cls = "pill-solid-black";
  } else if (["broken", "failed", "rejected", "blocked", "escalated", "error", "missed"].includes(s)) {
    cls = "pill-solid-brown";
  } else if (["needs_review", "unverifiable", "awaiting_approval", "pending", "processing", "missing"].includes(s)) {
    cls = "pill-dashed";
  }
  return `<span class="pill ${cls}">${statusGlyph(s)}${escapeHtml(s.replaceAll("_", " "))}</span>`;
}

function highlightQuotes(text, quotes) {
  let html = escapeHtml(text);
  for (const q of quotes || []) {
    const eq = escapeHtml(q);
    if (eq && html.includes(eq)) {
      html = html.replace(eq, `<span class="quote-hl">${eq}</span>`);
    }
  }
  return html;
}

function toast(msg) {
  const c = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => {
    el.classList.add("toast-exit");
    setTimeout(() => el.remove(), 220);
  }, 3200);
}

async function withBusy(btn, label, fn) {
  const orig = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span class="btn-spinner" aria-hidden="true"></span><span>${escapeHtml(label)}</span>`;
  try {
    return await fn();
  } finally {
    btn.disabled = false;
    btn.innerHTML = orig;
  }
}

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

/* ---------- Real-Time SSE Subscription ---------- */
function connectEventStream() {
  const streamText = document.getElementById("streamText");
  const streamDot = document.getElementById("streamDot");

  const es = new EventSource("/api/events");
  es.addEventListener("connected", () => {
    streamText.textContent = "Realtime Stream · Connected";
    streamDot.classList.add("pulse-dot-live");
    streamDot.classList.remove("pulse-dot-hollow");
  });

  const handleLiveUpdate = async (evt) => {
    try {
      const payload = JSON.parse(evt.data || "{}");
      await refreshState();
      if (state.tab === "chats") await loadChats();
      if (state.tab === "board") await loadBoard();
      if (state.tab === "records") await loadRecords();
      if (state.tab === "queue") await loadQueue();
      if (state.tab === "quality") {
        await loadTraces();
        if (payload.type === "evals_completed") await loadEvals();
      }
    } catch {
      // Ignore transient parse errors
    }
  };

  ["chat_ingested", "promises_extracted", "record_updated", "worker_tick", "action_decided", "evals_completed", "db_reset"].forEach((name) => {
    es.addEventListener(name, handleLiveUpdate);
  });

  es.onerror = () => {
    streamText.textContent = "Realtime Stream · Reconnecting";
    streamDot.classList.remove("pulse-dot-live");
    streamDot.classList.add("pulse-dot-hollow");
  };
}

/* ---------- Core State ---------- */
async function refreshState() {
  const data = await api("/api/state");
  state.clockMode = data.clock_mode || "realtime";

  const engine = document.getElementById("engineBadge");
  engine.innerHTML = `<span class="pulse-dot" aria-hidden="true"></span><span>${escapeHtml(
    data.mode === "live" ? `LIVE · ${data.model}` : `Model · ${data.model}`
  )}</span>`;

  const wBadge = document.getElementById("workerBadge");
  const runs = (data.heartbeat && data.heartbeat.runs_total) || 0;
  wBadge.innerHTML = `<span class="pulse-dot pulse-dot-brown" aria-hidden="true"></span><span>24×7 Worker · ${
    data.worker_running ? "Active" : "Standby"
  } (${runs})</span>`;

  if (state.clockMode !== "realtime") {
    document.getElementById("headerClockText").textContent = `SIMULATED · ${data.server_now_label}`;
    document.getElementById("sidebarClock").textContent = data.server_now_label;
  }

  const c = data.counts;
  document.getElementById("navCountTotal").textContent = c.total;
  document.getElementById("navCountQueue").textContent = c.pending_actions;
  document.getElementById("navCountRecords").textContent = c.records ?? 0;
  document.getElementById("kpiTotal").textContent = c.total;
  document.getElementById("kpiOpen").textContent = c.open;
  document.getElementById("kpiBroken").textContent = c.broken;
  document.getElementById("kpiReview").textContent = c.needs_review;
  document.getElementById("kpiKept").textContent = c.kept;
}

/* ---------- Tabs ---------- */
function switchTab(tab) {
  state.tab = tab;
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => {
    const active = p.id === `tab-${tab}`;
    p.classList.toggle("active", active);
  });
  const [title, sub] = PAGE_TITLES[tab] || ["Promise Keeper", ""];
  document.getElementById("pageTitle").textContent = title;
  document.getElementById("pageSub").textContent = sub;

  if (tab === "chats") loadChats();
  if (tab === "board") loadBoard();
  if (tab === "records") loadRecords();
  if (tab === "queue") loadQueue();
  if (tab === "quality") {
    loadEvals();
    loadTraces();
  }
}

/* ---------- Chats ---------- */
async function loadChats() {
  const data = await api("/api/chats");
  state.chats = data.chats;
  document.getElementById("chatCountMeta").textContent = `${data.chats.length} chat${data.chats.length === 1 ? "" : "s"}`;

  const wrap = document.getElementById("chatSelectWrap");
  const msgEl = document.getElementById("messageList");
  const pEl = document.getElementById("chatPromisesList");

  if (!data.chats.length) {
    wrap.classList.add("hidden");
    msgEl.innerHTML = `<div class="empty-state">No real chats stored yet. Submit a conversation on the left or POST to <code>/api/ingest/chat</code>.</div>`;
    pEl.innerHTML = "";
    return;
  }

  wrap.classList.remove("hidden");
  const sel = document.getElementById("chatSelect");
  const prev = state.selectedChatId && data.chats.some((c) => c.chat_id === state.selectedChatId)
    ? state.selectedChatId
    : data.chats[data.chats.length - 1].chat_id;

  sel.innerHTML = data.chats
    .map((c) => `<option value="${escapeHtml(c.chat_id)}">${escapeHtml(c.chat_id)} (${c.promise_count} promise${c.promise_count === 1 ? "" : "s"})</option>`)
    .join("");
  sel.value = prev;
  state.selectedChatId = prev;
  await loadChatDetail(prev);
}

async function loadChatDetail(chatId) {
  state.selectedChatId = chatId;
  const data = await api(`/api/chats/${encodeURIComponent(chatId)}`);
  const quotes = data.promises.map((p) => p.quote);

  document.getElementById("messageList").innerHTML = data.messages
    .map((m, idx) => {
      const isStaff = m.role === "staff";
      const body = isStaff ? highlightQuotes(m.text, quotes) : escapeHtml(m.text);
      return `
        <div class="msg-card stagger-item ${isStaff ? "staff" : "customer"}" style="--i:${idx};">
          <div class="msg-meta">
            <strong>${isStaff ? "Staff" : "Customer"}</strong>
            · <span class="mono">${escapeHtml(m.id)}</span>
            · ${escapeHtml(fmtDt(m.sent_at))}
            · Order: <span class="mono">${escapeHtml(m.order_id || "None")}</span>
          </div>
          <div class="msg-text">${body}</div>
        </div>
      `;
    })
    .join("");

  const listEl = document.getElementById("chatPromisesList");
  if (!data.promises.length) {
    listEl.innerHTML = `<div class="empty-state">No firm staff promises found in this conversation.</div>`;
  } else {
    listEl.innerHTML = data.promises
      .map((p, idx) => {
        const amt = p.amount != null ? ` · ₹${Number(p.amount).toLocaleString("en-IN")}` : "";
        return `
          <div class="promise-row stagger-item" style="--i:${idx};">
            <div class="promise-row-top">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                ${pill(p.status)}
                <strong>${escapeHtml(p.type.toUpperCase())}${escapeHtml(amt)}</strong>
              </div>
              <button class="btn btn-outline btn-sm" type="button" onclick="openEvidence('${escapeHtml(p.id)}')">Why?</button>
            </div>
            <div class="promise-quote">"${escapeHtml(p.quote)}"</div>
            <div class="promise-meta">
              <span>Due: <strong>${escapeHtml(p.due_at ? fmtDt(p.due_at) : "Needs review")}</strong></span>
              <span>Phrase: <code>${escapeHtml(p.due_phrase || "none")}</code></span>
              ${p.error_code ? `<span>Flag: <code>${escapeHtml(p.error_code)}</code></span>` : ""}
            </div>
          </div>
        `;
      })
      .join("");
  }
}

/* ---------- Promise Board ---------- */
async function loadBoard() {
  const data = await api(`/api/promises?bucket=${encodeURIComponent(state.bucket)}`);
  const el = document.getElementById("boardList");
  if (!data.promises.length) {
    el.innerHTML = `<div class="empty-state">No promises in this view yet. Ingest a real chat to start tracking.</div>`;
    return;
  }
  el.innerHTML = data.promises
    .map((p, idx) => {
      const amt = p.amount != null ? ` · ₹${Number(p.amount).toLocaleString("en-IN")}` : "";
      return `
        <div class="promise-row stagger-item" style="--i:${idx};">
          <div class="promise-row-top">
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
              ${pill(p.status)}
              <strong>${escapeHtml(p.type.toUpperCase())}${escapeHtml(amt)}</strong>
              <span class="meta-text mono">${escapeHtml(p.order_id || "MISSING")}</span>
            </div>
            <div style="display:flex;align-items:center;gap:10px;">
              <span class="meta-text">Due: <strong>${escapeHtml(p.due_at ? fmtDt(p.due_at) : "—")}</strong></span>
              <button class="btn btn-outline btn-sm" type="button" onclick="openEvidence('${escapeHtml(p.id)}')">Why?</button>
            </div>
          </div>
          <div class="promise-quote">"${escapeHtml(p.quote)}"</div>
          ${p.verdict_detail ? `<div class="meta-text">${escapeHtml(p.verdict_detail)}</div>` : ""}
        </div>
      `;
    })
    .join("");
}

/* ---------- Source Records ---------- */
async function loadRecords() {
  const data = await api("/api/records");
  const tbody = document.getElementById("recordsTableBody");
  if (!data.records.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="meta-text">No backend records yet. Add one on the left or POST to <code>/api/ingest/record</code>.</td></tr>`;
    return;
  }
  tbody.innerHTML = data.records
    .map(
      (r, idx) => `
      <tr class="stagger-item" style="--i:${idx};">
        <td class="mono">${escapeHtml(r.order_id)}</td>
        <td class="mono">${escapeHtml(r.type)}</td>
        <td>${pill(r.status)}</td>
        <td class="mono">${r.amount != null ? `₹${Number(r.amount).toLocaleString("en-IN")}` : "—"}</td>
        <td class="mono">${escapeHtml(r.reference)}</td>
        <td class="mono">${escapeHtml(fmtDt(r.updated_at))}</td>
      </tr>`
    )
    .join("");
}

/* ---------- Evidence Modal ---------- */
window.openEvidence = async function (promiseId) {
  const data = await api(`/api/promises/${encodeURIComponent(promiseId)}/evidence`);
  const p = data.promise;
  const recHtml = data.record
    ? `<pre class="json-box">${escapeHtml(JSON.stringify(data.record, null, 2))}</pre>`
    : `<div class="alert-box alert-review">NO_RECORD — missing proof is never treated as kept.</div>`;
  const auditHtml = data.audit.length
    ? data.audit
        .map(
          (a) =>
            `<div class="meta-text"><code>${escapeHtml(fmtDt(a.at))}</code> · <strong>${escapeHtml(a.event)}</strong> — ${escapeHtml(a.detail)}</div>`
        )
        .join("")
    : `<div class="meta-text">No audit entries yet.</div>`;

  document.getElementById("evidenceModalBody").innerHTML = `
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
      ${pill(p.status)}
      <strong>${escapeHtml(p.type.toUpperCase())}</strong>
      <code class="mono">${escapeHtml(p.order_id || "MISSING")}</code>
    </div>
    <div>
      <div class="label">Verbatim Staff Quote (${escapeHtml(p.message_id)})</div>
      <div class="msg-card staff"><div class="msg-text">"${escapeHtml(p.quote)}"</div></div>
    </div>
    <div>
      <div class="label">Backend Source Record</div>
      ${recHtml}
    </div>
    ${p.verdict_detail ? `<div class="alert-box alert-review">${escapeHtml(p.verdict_detail)}</div>` : ""}
    <div>
      <div class="label">Audit Trail</div>
      <div style="display:flex;flex-direction:column;gap:6px;">${auditHtml}</div>
    </div>
  `;
  document.getElementById("evidenceModal").classList.remove("hidden");
};

/* ---------- Approval Queue ---------- */
async function loadQueue() {
  const data = await api("/api/actions");
  const pendingEl = document.getElementById("queuePendingList");
  if (!data.pending.length) {
    pendingEl.innerHTML = `<div class="empty-state">No actions awaiting human approval right now.</div>`;
  } else {
    pendingEl.innerHTML = data.pending
      .map((a, idx) => {
        const guardBadge = a.guard_passed ? pill("pass") : pill("blocked");
        const recHtml = a.record
          ? `<pre class="json-box">${escapeHtml(JSON.stringify(a.record, null, 2))}</pre>`
          : `<div class="alert-box alert-blocked">NO_RECORD found in backend.</div>`;
        const warn = a.used_template
          ? `<div class="alert-box alert-review">Claim guard blocked the original draft and substituted a safe template: ${escapeHtml((a.guard_reasons || []).join("; "))}</div>`
          : "";
        return `
          <div class="queue-card stagger-item" style="--i:${idx};">
            <div class="queue-card-head">
              <div>
                <strong>${escapeHtml(a.kind)}</strong> · <code class="mono">${escapeHtml(a.id)}</code> · Order <code class="mono">${escapeHtml(a.order_id || "MISSING")}</code>
              </div>
              <div style="display:flex;align-items:center;gap:8px;"><span class="meta-text">Guard</span> ${guardBadge}</div>
            </div>
            ${warn}
            <div class="queue-cols">
              <div class="queue-col">
                <h3>Original Promise Quote</h3>
                <div class="promise-quote">"${escapeHtml(a.quote)}"</div>
                <div class="meta-text" style="margin-top:8px;">Type: <code>${escapeHtml(a.promise_type)}</code><br/>Due: ${escapeHtml(fmtDt(a.due_at))}</div>
              </div>
              <div class="queue-col">
                <h3>Backend Record</h3>
                ${recHtml}
              </div>
              <div class="queue-col">
                <h3>Proposed Customer Draft</h3>
                <label class="sr-only" for="draft-${escapeHtml(a.id)}">Draft message</label>
                <textarea class="textarea" rows="4" id="draft-${escapeHtml(a.id)}">${escapeHtml(a.draft)}</textarea>
                <div class="btn-row-left">
                  <button class="btn btn-ink btn-sm" type="button" onclick="decideAction('${escapeHtml(a.id)}','approve')">Approve</button>
                  <button class="btn btn-outline btn-sm" type="button" onclick="decideAction('${escapeHtml(a.id)}','edit')">Save edit</button>
                  <button class="btn btn-primary btn-sm" type="button" onclick="decideAction('${escapeHtml(a.id)}','reject')">Reject</button>
                </div>
              </div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  const decidedSec = document.getElementById("queueDecidedSection");
  const decidedEl = document.getElementById("queueDecidedList");
  if (!data.decided.length) {
    decidedSec.classList.add("hidden");
  } else {
    decidedSec.classList.remove("hidden");
    decidedEl.innerHTML = data.decided
      .map(
        (a, idx) => `
        <div class="decided-row stagger-item" style="--i:${idx};">
          ${pill(a.approval)}
          <code class="mono">${escapeHtml(a.id)}</code>
          <code class="mono">${escapeHtml(a.order_id || "MISSING")}</code>
          <span>${escapeHtml(a.kind)}</span>
          <span class="meta-text">${escapeHtml(a.draft.slice(0, 110))}…</span>
        </div>`
      )
      .join("");
  }
}

window.decideAction = async function (actionId, choice) {
  const textarea = document.getElementById(`draft-${actionId}`);
  const text = textarea ? textarea.value : "";
  await api(`/api/actions/${encodeURIComponent(actionId)}/decide`, {
    method: "POST",
    body: JSON.stringify({ choice, text }),
  });
  toast(`Action ${actionId}: ${choice}`);
  await Promise.all([refreshState(), loadQueue()]);
};

/* ---------- Quality & Traces ---------- */
function renderEvalReport(report) {
  const s1 = report.stage1_sample || {};
  const sf = report.stage1_fresh || {};
  const s2 = report.stage2_safety || {};
  document.getElementById("evalScoresGrid").innerHTML = `
    <div class="eval-stat">
      <div class="eval-stat-label">20-Chat Set</div>
      <div class="eval-stat-value">${s1.passed ?? 0}/${s1.total ?? 0}</div>
    </div>
    <div class="eval-stat">
      <div class="eval-stat-label">Fresh Held-Out</div>
      <div class="eval-stat-value">${sf.passed ?? 0}/${sf.total ?? 0}</div>
    </div>
    <div class="eval-stat">
      <div class="eval-stat-label">Stage 2 Safety</div>
      <div class="eval-stat-value">${s2.passed ?? 0}/${s2.total ?? 0}</div>
    </div>
  `;
  document.getElementById("evalDetails").innerHTML = `
    <div class="meta-text" style="margin-bottom:10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
      <span>Invented promises: <strong>${(s1.invented_promises ?? 0) + (sf.invented_promises ?? 0)}</strong></span>
      <span>Broken marked kept: <strong>${s2.broken_marked_kept ?? 0}</strong></span>
      <span>Go/No-Go: ${pill(report.go_no_go ? "pass" : "blocked")}</span>
    </div>
    <pre class="json-box" style="max-height:190px;overflow:auto;">${escapeHtml(JSON.stringify(report, null, 2))}</pre>
  `;
}

async function loadEvals() {
  const data = await api("/api/evals");
  if (!data.exists || !data.report) {
    document.getElementById("evalScoresGrid").innerHTML = "";
    document.getElementById("evalDetails").innerHTML = `<div class="empty-state">No eval report yet. Select <strong>Run live evals</strong> to execute against the active model.</div>`;
    return;
  }
  renderEvalReport(data.report);
}

async function loadTraces() {
  const data = await api("/api/traces");
  const tbody = document.getElementById("tracesTableBody");
  if (!data.traces.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="meta-text">No trace spans yet. Ingest a real chat or run the checker to emit spans.</td></tr>`;
    return;
  }
  tbody.innerHTML = data.traces
    .map(
      (t, idx) => `
      <tr class="stagger-item" style="--i:${idx};">
        <td class="mono">${escapeHtml(fmtDt(t.timestamp))}</td>
        <td class="mono">${escapeHtml(t.trace_id)}</td>
        <td class="mono">${escapeHtml(t.name)}</td>
        <td>${pill(t.status)}</td>
        <td class="mono">${escapeHtml(t.duration_ms)} ms</td>
        <td class="mono" style="max-width:340px;word-break:break-word;">${escapeHtml(JSON.stringify(t.attributes || {}))}</td>
      </tr>`
    )
    .join("");
}

/* ---------- Event Wiring ---------- */
document.addEventListener("DOMContentLoaded", async () => {
  startLiveClockTicker();
  connectEventStream();

  document.querySelectorAll(".nav-item").forEach((btn) =>
    btn.addEventListener("click", () => switchTab(btn.dataset.tab))
  );

  document.getElementById("chatSelect").addEventListener("change", (e) => loadChatDetail(e.target.value));

  document.getElementById("btnExtractChat").addEventListener("click", async (e) => {
    if (!state.selectedChatId) return;
    await withBusy(e.currentTarget, "Scanning…", async () => {
      const res = await api(`/api/chats/${encodeURIComponent(state.selectedChatId)}/extract`, { method: "POST" });
      const rejEl = document.getElementById("chatRejectedBox");
      if (res.rejected && res.rejected.length) {
        rejEl.innerHTML = `<div class="alert-box alert-blocked" style="margin-top:10px;">${res.rejected.map((r) => `<div><code>${escapeHtml(r.error_code)}</code>: ${escapeHtml(r.reason)}</div>`).join("")}</div>`;
      } else {
        rejEl.innerHTML = "";
      }
      toast(`Scanned ${res.chat_id} (${res.source}): ${res.promises.length} promise(s)`);
      await Promise.all([refreshState(), loadChats()]);
    });
  });

  document.getElementById("btnExtractCustom").addEventListener("click", async (e) => {
    const out = document.getElementById("customResult");
    try {
      await withBusy(e.currentTarget, "Analyzing…", async () => {
        const res = await api("/api/chats/custom", {
          method: "POST",
          body: JSON.stringify({
            chat_id: document.getElementById("customChatId").value.trim(),
            order_id: document.getElementById("customOrderId").value.trim(),
            customer_text: document.getElementById("customCustomerText").value,
            staff_text: document.getElementById("customStaffText").value,
          }),
        });
        state.selectedChatId = res.chat_id;
        if (!res.promises.length) {
          out.innerHTML = `<div class="alert-box alert-review">No firm staff promises found (${escapeHtml(res.source)}).</div>`;
        } else {
          out.innerHTML = `<div class="alert-box alert-passed">Found ${res.promises.length} verified promise(s) via <code>${escapeHtml(res.source)}</code>.</div>`;
        }
        if (res.rejected && res.rejected.length) {
          out.innerHTML += `<div class="alert-box alert-blocked">${res.rejected.map((r) => `<div><code>${escapeHtml(r.error_code)}</code>: ${escapeHtml(r.reason)}</div>`).join("")}</div>`;
        }
        toast(`Ingested ${res.chat_id}`);
        await Promise.all([refreshState(), loadChats()]);
      });
    } catch (err) {
      out.innerHTML = `<div class="alert-box alert-blocked">${escapeHtml(err.message)}</div>`;
    }
  });

  document.getElementById("btnSaveRecord").addEventListener("click", async (e) => {
    const out = document.getElementById("recordResult");
    try {
      await withBusy(e.currentTarget, "Saving…", async () => {
        const amountRaw = document.getElementById("recAmount").value;
        const res = await api("/api/ingest/record", {
          method: "POST",
          body: JSON.stringify({
            order_id: document.getElementById("recOrderId").value.trim(),
            type: document.getElementById("recType").value,
            status: document.getElementById("recStatus").value.trim(),
            amount: amountRaw ? Number(amountRaw) : null,
            reference: document.getElementById("recReference").value.trim(),
          }),
        });
        out.innerHTML = `<div class="alert-box alert-passed">Saved record <code>${escapeHtml(res.reference)}</code> for <code>${escapeHtml(res.order_id)}</code>. Checker ran immediately (${res.worker_tick.checked_count} evaluated).</div>`;
        toast(`Record ${res.reference} saved`);
        await Promise.all([refreshState(), loadRecords()]);
      });
    } catch (err) {
      out.innerHTML = `<div class="alert-box alert-blocked">${escapeHtml(err.message)}</div>`;
    }
  });

  document.getElementById("btnRefreshRecords").addEventListener("click", loadRecords);

  document.getElementById("btnRunChecker").addEventListener("click", async (e) => {
    await withBusy(e.currentTarget, "Checking…", async () => {
      const res = await api("/api/checker/run", { method: "POST" });
      toast(`Checker evaluated ${res.checked_count} due promise(s)`);
      await refreshState();
      if (state.tab === "board") await loadBoard();
      if (state.tab === "queue") await loadQueue();
    });
  });

  document.getElementById("btnLoadSample").addEventListener("click", async (e) => {
    await withBusy(e.currentTarget, "Loading…", async () => {
      const res = await api("/api/reset", { method: "POST", body: JSON.stringify({ seed: true }) });
      const s = res.summary || {};
      state.selectedChatId = null;
      toast(`Loaded ${s.chats || 20} chats and ${s.records || 11} source records.`);
      await Promise.all([refreshState(), loadChats()]);
      if (state.tab === "board") await loadBoard();
      if (state.tab === "records") await loadRecords();
      if (state.tab === "queue") await loadQueue();
    });
  });

  document.getElementById("btnReset").addEventListener("click", async (e) => {
    await withBusy(e.currentTarget, "Clearing…", async () => {
      await api("/api/reset", { method: "POST", body: JSON.stringify({ seed: false }) });
      state.selectedChatId = null;
      toast("Database cleared (0 mock rows).");
      await Promise.all([refreshState(), loadChats()]);
      if (state.tab === "board") await loadBoard();
      if (state.tab === "records") await loadRecords();
      if (state.tab === "queue") await loadQueue();
    });
  });

  document.querySelectorAll("#boardFilters .seg-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.bucket = btn.dataset.bucket;
      document.querySelectorAll("#boardFilters .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      loadBoard();
    })
  );

  document.getElementById("btnTestGuard").addEventListener("click", async (e) => {
    const out = document.getElementById("guardResult");
    await withBusy(e.currentTarget, "Verifying…", async () => {
      const draft = document.getElementById("guardDraftInput").value;
      const data = await api("/api/guard/test", {
        method: "POST",
        body: JSON.stringify({
          draft,
          order_id: document.getElementById("guardOrderInput").value.trim(),
          record_status: document.getElementById("guardStatusInput").value,
        }),
      });
      const g = data.result;
      if (g.passed) {
        out.innerHTML = `<div class="alert-box alert-passed"><strong>GUARD PASSED</strong> — claims match record status <code>${escapeHtml(data.facts.record_status)}</code>.</div>`;
      } else {
        out.innerHTML = `
          <div class="alert-box alert-blocked">
            <strong>GUARD BLOCKED UNSAFE DRAFT</strong>
            <ul style="margin:6px 0 0 18px;padding:0;">
              ${g.reasons.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}
            </ul>
          </div>
          <div class="label">Safe Fallback Template Substituted</div>
          <div class="alert-box alert-review">${escapeHtml(g.safe_draft)}</div>
        `;
      }
    });
  });

  document.getElementById("btnRunEvals").addEventListener("click", async (e) => {
    await withBusy(e.currentTarget, "Running…", async () => {
      const data = await api("/api/evals/run", { method: "POST" });
      renderEvalReport(data.report);
      toast("Live eval suite finished.");
    });
  });

  document.getElementById("btnRefreshTraces").addEventListener("click", loadTraces);

  document.getElementById("btnCloseModal").addEventListener("click", () => {
    document.getElementById("evidenceModal").classList.add("hidden");
  });
  document.getElementById("evidenceModal").addEventListener("click", (e) => {
    if (e.target.id === "evidenceModal") document.getElementById("evidenceModal").classList.add("hidden");
  });

  await Promise.all([refreshState(), loadChats()]);
});
