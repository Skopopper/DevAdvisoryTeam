// Chat page. All sending goes through submitMessage(text), so a future speech
// input (rendered into #mic-slot) only needs to call it with the transcript.
const HISTORY_SEND = 6;          // last N messages sent with each request
const CHAT_KEY = "dat.chat";     // this tab's copy of the open chat
const CONV_KEY = "dat.conv";     // id of the open chat in the database (when storage is on)

const els = {
  strip: document.getElementById("team-strip"),
  messages: document.getElementById("messages"),
  empty: document.getElementById("empty"),
  form: document.getElementById("composer"),
  input: document.getElementById("input"),
  send: document.getElementById("send"),
  count: document.getElementById("count"),
  modeLabel: document.getElementById("mode-label"),
  analysis: document.getElementById("analysis-body"),
  details: document.getElementById("analysis-details"),
};

const state = {
  experts: {},      // id -> {display_name, persona, role, stage, web_search}
  mode: "auto",     // "auto" | "team" | "orchestrator" | advisor id
  chat: [],         // [{role, content, speaker?, id?, proposals?}]
  conversationId: null,
  storage: false,   // server has a database: chats are saved and listed in History
  busy: false,
};

// One hue per agent, spread around the wheel so 10+ avatars stay distinguishable.
const HUES = {
  "orchestrator": 265, "idea-validation": 190, "product-designer": 330, "build-lead": 210,
  "release-compliance": 150, "growth-advisor": 30, "revenue-advisor": 95, "retention-support": 0,
  "business-ops": 55, "trend-scout": 285,
};
const STAGE_LABELS = {
  1: "Idea & validation", 2: "Design", 3: "Build with AI", 4: "Test & release",
  5: "Launch & marketing", 6: "Revenue", 7: "After launch", 8: "Business",
};

// Agents go by first name only; the avatar shows its first letter.
function initial(name) {
  return (name.trim()[0] || "?").toUpperCase();
}
function avatar(id, size = "") {
  const ex = state.experts[id];
  const name = ex ? ex.display_name : "?";
  return `<span class="avatar ${size}" style="--hue:${HUES[id] ?? 220}" aria-hidden="true">${escapeHtml(initial(name))}</span>`;
}

// ---------- team strip (mode picker) ----------
// Groups: answer modes | Chief of Staff | stages 1–8 | trend scout. One radiogroup with a roving
// tabindex: Tab enters/leaves the strip, arrow keys / Home / End move the selection.
function stripOptions() {
  const ex = Object.entries(state.experts);
  const orch = state.experts.orchestrator;
  const card = ([id, e], sub, badge = "") => ({ id, title: e.display_name, sub, tip: e.persona, icon: avatar(id), badge });
  return [
    { group: "Modes", items: [
      { id: "auto", title: "Auto", sub: "Analysis picks up to 3", tip: "NLP routing picks up to 3 stage advisors", icon: '<span class="avatar avatar-auto" aria-hidden="true">⚡</span>' },
      { id: "team", title: "Whole team", sub: `Merged by ${orch ? orch.display_name : "Amara"}`, tip: "Routed advisors answer, then the Chief of Staff merges one plan", icon: '<span class="avatar avatar-auto" aria-hidden="true">✦</span>' },
    ] },
    { group: "Chief of Staff", items: orch ? [card(["orchestrator", orch], "What's next & deadlines")] : [] },
    { group: "Stages", items: ex.filter(([, e]) => e.role === "advisor").sort((a, b) => a[1].stage - b[1].stage)
        .map((x) => card(x, STAGE_LABELS[x[1].stage] ?? "", x[1].stage)) },
    { group: "Trends", items: ex.filter(([, e]) => e.role === "on-demand")
        .map((x) => card(x, x[1].web_search ? "Memes & trends · web" : "On demand", x[1].web_search ? "🔎" : "")) },
  ].filter((g) => g.items.length);
}

function renderStrip() {
  els.strip.innerHTML = stripOptions().map((g) => `
    <div class="strip-group" role="presentation">
      <span class="strip-label" aria-hidden="true">${escapeHtml(g.group)}</span>
      <div class="strip-items" role="presentation">${g.items.map((o) => `
        <button type="button" class="member" role="radio" data-mode="${o.id}" title="${escapeHtml(o.tip)}"
          aria-checked="${state.mode === o.id}" tabindex="${state.mode === o.id ? 0 : -1}"
          aria-label="${escapeHtml(o.title)}: ${escapeHtml(o.sub)}">
          <span class="member-icon">${o.icon}${o.badge ? `<span class="member-badge" aria-hidden="true">${escapeHtml(String(o.badge))}</span>` : ""}</span>
          <span class="member-text"><span class="member-name">${escapeHtml(o.title)}</span>
          <span class="member-sub">${escapeHtml(o.sub)}</span></span>
        </button>`).join("")}</div>
    </div>`).join("");
  els.strip.querySelectorAll(".member").forEach((b) =>
    b.addEventListener("click", () => setMode(b.dataset.mode)));
  updateStripScroll();
  updateModeLabel();
}

function members() { return [...els.strip.querySelectorAll(".member")]; }

function setMode(mode, { focus = "input" } = {}) {
  state.mode = mode;
  members().forEach((b) => {
    const on = b.dataset.mode === mode;
    b.setAttribute("aria-checked", String(on));
    b.tabIndex = on ? 0 : -1;
    if (on) {
      b.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
      if (focus === "card") b.focus();
    }
  });
  updateModeLabel();
  if (focus === "input") els.input.focus();
}

els.strip.addEventListener("keydown", (e) => {
  const list = members();
  const i = list.findIndex((b) => b.dataset.mode === state.mode);
  const next = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: list.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  setMode(list[(next + list.length) % list.length].dataset.mode, { focus: "card" });
});

// Scroll buttons + fade edges appear only when the strip overflows.
const stripWrap = document.getElementById("team-wrap");
function updateStripScroll() {
  const s = els.strip;
  const max = s.scrollWidth - s.clientWidth;
  stripWrap.classList.toggle("can-left", s.scrollLeft > 4);
  stripWrap.classList.toggle("can-right", s.scrollLeft < max - 4);
}
els.strip.addEventListener("scroll", updateStripScroll, { passive: true });
window.addEventListener("resize", updateStripScroll);
document.querySelectorAll(".strip-nav").forEach((b) => b.addEventListener("click", () => {
  els.strip.scrollBy({ left: Number(b.dataset.dir) * els.strip.clientWidth * 0.8, behavior: "smooth" });
}));

function updateModeLabel() {
  const m = state.mode;
  const name = (id) => state.experts[id]?.display_name ?? id;
  els.modeLabel.textContent =
    m === "auto" ? "Answering: up to 3 advisors picked by the analysis (memes and trends go to Jonas)"
    : m === "team" ? `Answering: the routed advisors, then ${name("orchestrator")} merges a plan`
    : m === "orchestrator" ? `Answering: ${name(m)} (Chief of Staff): next steps, milestones, deadlines`
    : state.experts[m]?.web_search ? `Answering: ${name(m)} only, with live web search (up to 3 searches)`
    : `Answering: ${name(m)} only`;
}

// ---------- chat rendering ----------
function saveChat() {
  storageSet(sessionStorage, CHAT_KEY, JSON.stringify(state.chat));
  storageSet(sessionStorage, CONV_KEY, state.conversationId);
}

function clearMessages() {
  els.messages.querySelectorAll(".msg").forEach((m) => m.remove());
  els.empty.hidden = false;
  els.analysis.innerHTML = '<p class="muted">Send a message to see its tokens, sentiment, keywords, entities and routing.</p>';
}

function renderChat() {
  clearMessages();
  state.chat.forEach((m) => appendMessage(m, { reason: m.reason }));
}

// Open chat: from the database when saved there (fresh on every device), else this tab's copy.
async function loadChat() {
  state.conversationId = storageGet(sessionStorage, CONV_KEY);
  if (state.storage && state.conversationId) {
    try { await openConversation(state.conversationId, { closeDrawer: false }); return; } catch { /* fall back */ }
  }
  try { state.chat = JSON.parse(storageGet(sessionStorage, CHAT_KEY) || "[]"); } catch { state.chat = []; }
  renderChat();
}

// Saved message (database row) -> chat message as the UI keeps it.
function fromSaved(m) {
  if (m.role === "user") return { role: "user", content: m.content };
  const meta = m.meta || {};
  return { role: "assistant", id: m.agent_id, speaker: m.speaker, content: m.content, reason: meta.reason,
    merged: !!meta.merged, inputs: meta.inputs, proposals: m.proposals || [] };
}

async function openConversation(id, { closeDrawer = true } = {}) {
  const conv = await api(`/api/conversations/${encodeURIComponent(id)}`);
  state.conversationId = conv.id;
  state.chat = conv.messages.map(fromSaved);
  const last = conv.last_mode;
  if (last && (last === "auto" || last === "team" || state.experts[last])) setMode(last, { focus: "none" });
  saveChat();
  renderChat();
  markActiveHistory();
  if (closeDrawer) toggleHistory(false);
}

// ---------- history drawer ----------
const hist = {
  panel: document.getElementById("history"),
  list: document.getElementById("history-list"),
  toggle: document.getElementById("history-toggle"),
  backdrop: document.getElementById("history-backdrop"),
};

function toggleHistory(open) {
  hist.panel.hidden = !open;
  hist.backdrop.hidden = !open;
  hist.toggle.setAttribute("aria-expanded", String(open));
  if (open) { refreshHistory(); document.getElementById("history-close").focus(); }
}

function markActiveHistory() {
  hist.list.querySelectorAll("li").forEach((li) =>
    li.classList.toggle("active", li.dataset.id === state.conversationId));
}

function modeName(mode) {
  return mode === "auto" ? "Auto" : mode === "team" ? "Whole team" : state.experts[mode]?.display_name || mode;
}

async function refreshHistory() {
  if (!state.storage) return;
  try {
    const { conversations } = await api("/api/conversations");
    hist.list.innerHTML = conversations.length ? conversations.map((c) => `
      <li data-id="${escapeHtml(c.id)}">
        <button type="button" class="history-open" data-act="open">
          <span class="history-title">${escapeHtml(c.title)}</span>
          <span class="muted small">${escapeHtml(fmtDate(c.updated_at))} · ${escapeHtml(modeName(c.last_mode))} · ${c.message_count} messages</span>
        </button>
        <button type="button" class="btn btn-ghost history-del" data-act="delete" aria-label="Delete chat: ${escapeHtml(c.title)}">Delete</button>
      </li>`).join("") : '<li class="muted small">No saved chats yet.</li>';
    markActiveHistory();
  } catch (err) {
    hist.list.innerHTML = `<li class="error">${escapeHtml(err.message)}</li>`;
  }
}

hist.list.addEventListener("click", async (e) => {
  const btn = e.target.closest("button");
  const li = e.target.closest("li[data-id]");
  if (!btn || !li) return;
  const id = li.dataset.id;
  if (btn.dataset.act === "open") {
    try { await openConversation(id); } catch (err) { alert(err.message); }
  } else if (btn.dataset.act === "delete") {
    const title = li.querySelector(".history-title").textContent;
    if (!confirm(`Delete "${title}"? This can't be undone.`)) return;
    try {
      await api(`/api/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
      if (id === state.conversationId) newChat();
      refreshHistory();
    } catch (err) { alert(err.message); }
  }
});
hist.toggle.addEventListener("click", () => toggleHistory(hist.panel.hidden));
document.getElementById("history-close").addEventListener("click", () => { toggleHistory(false); hist.toggle.focus(); });
hist.backdrop.addEventListener("click", () => toggleHistory(false));
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !hist.panel.hidden) toggleHistory(false); });

function cardHead(m, reason) {
  const ex = state.experts[m.id] || { display_name: m.speaker || "Advisor" };
  return `<div class="card-head">
      <span class="card-name">${escapeHtml(ex.display_name)}</span>
      ${m.merged ? '<span class="tag">Team plan</span>' : ""}
      ${reason ? `<span class="card-reason" title="${escapeHtml(reason)}">${escapeHtml(reason)}</span>` : ""}
    </div>`;
}
function cardBody(m) {
  return `<div class="card-body">${m.error ? `<p>${escapeHtml(m.error)}</p>` : renderMarkdown(m.content)}</div>`;
}

// m.merged: Amara's team plan (the only card with the Team plan tag/style).
// m.inputs: the advisors' answers behind that plan, shown collapsed under it.
function appendMessage(m, extra = {}) {
  els.empty.hidden = true;
  const div = document.createElement("div");
  if (m.role === "user") {
    div.className = "msg msg-user";
    div.innerHTML = `<div class="bubble">${escapeHtml(m.content).replace(/\n/g, "<br>")}</div>`;
  } else {
    const inputs = m.inputs || [];
    div.className = `msg msg-advisor${m.merged ? " msg-merged" : ""}${m.error ? " msg-error" : ""}`;
    div.innerHTML = `
      ${avatar(m.id)}
      <div class="card">
        ${cardHead(m, extra.reason)}
        ${cardBody(m)}
        ${proposalsHtml(m.proposals)}
        ${inputs.length ? `
        <details class="inputs">
          <summary>See each advisor's input (${inputs.length})</summary>
          ${inputs.map((a) => `
            <div class="input ${a.error ? "msg-error" : ""}">
              <div class="input-head">${avatar(a.id, "avatar-sm")}${cardHead(a, a.reason)}</div>
              ${cardBody(a)}
            </div>`).join("")}
        </details>` : ""}
      </div>`;
  }
  els.messages.appendChild(div);
  bindProposals(div, (p) => {
    // Keep this tab's copy in sync so a reload shows the resolved state.
    state.chat.forEach((msg) => (msg.proposals || []).forEach((q) => { if (q.id === p.id) Object.assign(q, p); }));
    saveChat();
  });
  div.scrollIntoView({ behavior: "smooth", block: "end" });
  return div;
}

function showTyping(ids) {
  const div = document.createElement("div");
  div.className = "msg msg-advisor typing";
  const names = ids.map((id) => state.experts[id]?.display_name || id).join(", ");
  div.innerHTML = `<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span><span class="muted">${escapeHtml(names)} ${ids.length > 1 ? "are" : "is"} thinking…</span>`;
  els.messages.appendChild(div);
  div.scrollIntoView({ behavior: "smooth", block: "end" });
  return div;
}

// ---------- analysis panel ----------
function chips(items, cls = "") {
  return items.length ? `<div class="chips">${items.map((t) => `<span class="chip ${cls}">${t}</span>`).join("")}</div>`
    : '<p class="muted small">none</p>';
}

function renderAnalysis(analysis, routing, mode) {
  const n = analysis.nltk, s = analysis.spacy, sent = n.sentiment;
  const pct = ((sent.compound + 1) / 2) * 100;
  const routeRows = routing.map((r) => `
    <li>${avatar(r.id, "avatar-sm")}<div><strong>${escapeHtml(state.experts[r.id]?.display_name || r.id)}</strong>
      ${r.score !== null && r.score !== undefined ? `<span class="score">score ${r.score}</span>` : ""}
      <div class="muted small">${escapeHtml(r.reason)}</div></div></li>`).join("");
  els.analysis.innerHTML = `
    <section class="panel">
      <h3>Routing <span class="muted small">${mode === "auto" || mode === "team" ? "routing-map rules" : "chosen by you"}</span></h3>
      <ul class="route-list">${routeRows}</ul>
    </section>
    <section class="panel">
      <h3>Sentiment <span class="muted small">NLTK VADER</span></h3>
      <div class="sentiment">
        <span class="sent-label sent-${sent.label}">${sent.label}</span>
        <span class="mono">${sent.compound >= 0 ? "+" : ""}${sent.compound.toFixed(2)}</span>
      </div>
      <div class="meter" role="img" aria-label="Compound score ${sent.compound.toFixed(2)} on a scale from -1 to +1">
        <span class="meter-mark" style="left:${pct}%"></span>
      </div>
      <div class="meter-scale muted small"><span>−1</span><span>0</span><span>+1</span></div>
      <p class="muted small">neg ${sent.neg.toFixed(2)} · neu ${sent.neu.toFixed(2)} · pos ${sent.pos.toFixed(2)}</p>
    </section>
    <section class="panel">
      <h3>Entities <span class="muted small">spaCy + EntityRuler</span></h3>
      ${chips(s.entities.map((e) => `${escapeHtml(e.text)} <small class="lbl lbl-${e.label}">${e.label}${e.id ? " · " + escapeHtml(e.id) : ""}</small>`), "chip-ent")}
    </section>
    <section class="panel">
      <h3>Keywords <span class="muted small">NLTK FreqDist</span></h3>
      ${chips(n.keywords.map(([w, c]) => `${escapeHtml(w)}${c > 1 ? ` <small>×${c}</small>` : ""}`))}
    </section>
    <section class="panel">
      <h3>Noun chunks <span class="muted small">spaCy</span></h3>
      ${chips(s.noun_chunks.map(escapeHtml))}
    </section>
    <section class="panel">
      <h3>Tokens <span class="muted small">NLTK</span></h3>
      <div class="stats">
        <div><strong>${n.token_count}</strong><span class="muted small">tokens</span></div>
        <div><strong>${n.sentences.length}</strong><span class="muted small">sentences</span></div>
        <div><strong>${n.stopwords_removed}</strong><span class="muted small">stopwords removed</span></div>
      </div>
      <details class="tokens"><summary class="small">Show tokens</summary>
        <div class="chips">${n.tokens.map((t) => `<span class="chip chip-tok">${escapeHtml(t)}</span>`).join("")}</div>
      </details>
    </section>`;
}

// ---------- sending ----------
async function submitMessage(text) {
  text = text.trim();
  if (!text || state.busy) return;
  state.busy = true;
  els.send.disabled = true;

  const history = state.chat.slice(-HISTORY_SEND).map(({ role, content, speaker }) => ({ role, content, speaker }));
  const userMsg = { role: "user", content: text };
  state.chat.push(userMsg);
  saveChat();
  appendMessage(userMsg);
  els.input.value = "";
  autosize();

  let typing;
  try {
    // 1) Fast: analysis + routing, shown before any advisor answers.
    const pre = await api("/api/analyze", { method: "POST", body: { message: text } });
    const isAdvisor = state.mode !== "auto" && state.mode !== "team";  // picked one agent directly
    const routing = isAdvisor ? [{ id: state.mode, score: null, reason: "picked by you" }] : pre.routing;
    renderAnalysis(pre.analysis, routing, state.mode);
    typing = showTyping(routing.map((r) => r.id));

    // 2) Answers from Claude.
    const res = await api("/api/chat", { method: "POST",
      body: { message: text, mode: state.mode, history, conversation_id: state.conversationId } });
    if (res.conversation_id) state.conversationId = res.conversation_id;
    typing.remove();
    const reasons = Object.fromEntries(res.routing.map((r) => [r.id, r.reason]));
    // a.content = answer text plus its web sources (the server adds them, so they are saved too).
    const toMsg = (a) => ({ role: "assistant", id: a.id, speaker: a.display_name, content: a.content ?? a.text ?? "",
      error: a.error, reason: reasons[a.id], proposals: a.proposals || [] });
    const inputs = res.answers.map(toMsg);
    if (res.merged) {
      // Whole team: one card with Amara's plan; advisors' inputs collapsed inside it.
      const plan = { ...toMsg(res.merged), merged: true, reason: "", inputs };
      appendMessage(plan);
      if (!plan.error) state.chat.push(plan);
    } else {
      inputs.forEach((m) => {
        appendMessage(m, { reason: m.reason });
        if (!m.error) state.chat.push(m);
      });
    }
    saveChat();
    if (state.storage && !hist.panel.hidden) refreshHistory();
    if (state.storage && res.saved === false) {
      appendMessage({ role: "assistant", id: "system", speaker: "System", error: "This chat couldn't be saved to the database." });
    }
  } catch (err) {
    typing?.remove();
    appendMessage({ role: "assistant", id: "system", speaker: "System", error: err.message });
  } finally {
    state.busy = false;
    els.send.disabled = false;
    els.input.focus();
  }
}

function autosize() {
  els.input.style.height = "auto";
  els.input.style.height = Math.min(els.input.scrollHeight, 200) + "px";
  els.count.textContent = els.input.value.length;
}

els.form.addEventListener("submit", (e) => { e.preventDefault(); submitMessage(els.input.value); });
els.input.addEventListener("input", autosize);
els.input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submitMessage(els.input.value); }
});
document.querySelectorAll(".js-example").forEach((b) =>
  b.addEventListener("click", () => submitMessage(b.textContent)));
function newChat() {
  state.chat = [];
  state.conversationId = null;
  saveChat();
  clearMessages();
  markActiveHistory();
}
document.getElementById("new-chat").addEventListener("click", newChat);
// Analysis panel: open on desktop, collapsed on phones (it sits below the chat there).
const narrow = window.matchMedia("(max-width: 900px)");
els.details.open = !narrow.matches;
narrow.addEventListener("change", (e) => { els.details.open = !e.matches; });

setupGate(async () => {
  try {
    const { experts, storage } = await api("/api/experts");
    state.experts = Object.fromEntries(experts.map((e) => [e.id, e]));
    state.storage = !!storage;
    hist.toggle.hidden = !state.storage;
    renderStrip();
    if (!els.messages.querySelector(".msg")) await loadChat();
  } catch (err) {
    els.modeLabel.textContent = err.message;
  }
});
