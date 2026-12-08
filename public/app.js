// Chat page. All sending goes through submitMessage(text), so a future speech
// input (rendered into #mic-slot) only needs to call it with the transcript.
const HISTORY_SEND = 6;          // last N messages sent with each request
const CHAT_KEY = "dat.chat";     // this tab's copy of the open chat
const CONV_KEY = "dat.conv";     // id of the open chat in the database (when storage is on)
const PROJECT_KEY = "dat.project"; // active project id for this browser session ("" = brainstorm)

const els = {
  strip: document.getElementById("team-strip"),
  messages: document.getElementById("messages"),
  empty: document.getElementById("empty"),
  form: document.getElementById("composer"),
  input: document.getElementById("input"),
  send: document.getElementById("send"),
  count: document.getElementById("count"),
  modeLabel: document.getElementById("mode-label"),
  analysis: document.getElementById("why-body"),
  details: document.getElementById("why"),
  switcher: document.getElementById("project-switch"),
};

const state = {
  experts: {},      // id -> {display_name, persona, role, stage, web_search}
  mode: "auto",     // "auto" | "team" | "orchestrator" | advisor id
  chat: [],         // [{role, content, speaker?, id?, proposals?}]
  conversationId: null,
  storage: false,   // server has a database: chats are saved and listed in History
  projectsReady: false, // projects, ideas and the flat notebook are available
  projects: [],     // active projects
  projectId: storageGet(sessionStorage, PROJECT_KEY) || "",   // "" = brainstorm: no project file goes to anyone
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

let archivedNote = "";
function projectLabel() {
  const p = state.projects.find((x) => x.id === state.projectId);
  return p ? `Project: ${p.name}` : "Brainstorm: no project attached";
}
function updateModeLabel() {
  const m = state.mode;
  const name = (id) => state.experts[id]?.display_name ?? id;
  const prefix = (state.projectsReady ? projectLabel() + " · " : "") + (archivedNote ? archivedNote + " · " : "");
  els.modeLabel.textContent = prefix + (
    m === "auto" ? "Answering: up to 3 advisors picked by the analysis (memes and trends go to Jonas)"
    : m === "team" ? `Answering: the routed advisors, then ${name("orchestrator")} merges a plan`
    : m === "orchestrator" ? `Answering: ${name(m)} (Chief of Staff): next steps, milestones, deadlines`
    : state.experts[m]?.web_search ? `Answering: ${name(m)} only, with live web search (up to 3 searches)`
    : `Answering: ${name(m)} only`);
}

// ---------- chat rendering ----------
function saveChat() {
  storageSet(sessionStorage, CHAT_KEY, JSON.stringify(state.chat));
  storageSet(sessionStorage, CONV_KEY, state.conversationId);
}

function clearMessages() {
  els.messages.querySelectorAll(".msg").forEach((m) => m.remove());
  els.empty.hidden = false;
  els.analysis.innerHTML = '<p class="muted small">Send a message to see why these advisors were picked.</p>';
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
    merged: !!meta.merged, inputs: meta.inputs, proposals: m.proposals || [], mid: m.id };
}

async function openConversation(id, { closeDrawer = true } = {}) {
  const conv = await api(`/api/conversations/${encodeURIComponent(id)}`);
  state.conversationId = conv.id;
  state.chat = conv.messages.map(fromSaved);
  // A chat opens in its own project. If that project is archived, stay in brainstorm until it is restored.
  const own = conv.project_id && state.projects.some((p) => p.id === conv.project_id) ? conv.project_id : "";
  await setProject(own);
  archivedNote = conv.project_id && !own ? "This chat belongs to an archived project. Restore it on the Project page to continue there." : "";
  updateModeLabel();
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
        ${messageActions(m)}
        <div class="draft-slot"></div>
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
  bindMessageActions(div, m);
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

// ---------- "why these advisors?" (collapsed line: routing reason + sentiment) ----------
function renderAnalysis(analysis, routing, mode) {
  const sent = analysis.nltk.sentiment;
  const byName = routing.some((r) => r.reason?.startsWith("addressed by name"));
  const byItem = routing.some((r) => r.reason?.startsWith("answering item"));
  const routeRows = routing.map((r) => `
    <li>${avatar(r.id, "avatar-sm")}<div><strong>${escapeHtml(state.experts[r.id]?.display_name || r.id)}</strong>
      ${r.score !== null && r.score !== undefined ? `<span class="score">score ${r.score}</span>` : ""}
      <div class="muted small">${escapeHtml(r.reason)}</div></div></li>`).join("");
  els.analysis.innerHTML = `
    <ul class="route-list">${routeRows}</ul>
    <p class="small">Sentiment: <span class="sent-label sent-${sent.label}">${sent.label}</span>
      <span class="mono">${sent.compound >= 0 ? "+" : ""}${sent.compound.toFixed(2)}</span>
      <span class="muted">(NLTK VADER; ${byName ? "addressed by name, keyword routing skipped" : byItem ? "numbered reply: each item went to its owner in the last list" : mode === "auto" || mode === "team" ? "advisors picked by the routing rules" : "advisor chosen by you"})</span></p>`;
}

// ---------- sending ----------
async function submitMessage(text, { ideaId = null } = {}) {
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
    // (history and mode let the server resolve "Amara, ..." addressing and "rerun" the same way /api/chat will)
    const pre = await api("/api/analyze", { method: "POST", body: { message: text, mode: state.mode, history } });
    const isAdvisor = state.mode !== "auto" && state.mode !== "team" && !pre.directed;  // picked one agent directly
    const routing = isAdvisor ? [{ id: state.mode, score: null, reason: "picked by you" }] : pre.routing;
    renderAnalysis(pre.analysis, routing, pre.directed ? "auto" : state.mode);
    typing = showTyping(routing.map((r) => r.id));

    // 2) Answers from Claude.
    const res = await api("/api/chat", { method: "POST",
      body: { message: text, mode: state.mode, history, conversation_id: state.conversationId,
        project_id: state.projectsReady && state.projectId ? state.projectId : null, idea_id: ideaId } });
    typing.remove();
    if (res.needs_choice) {  // several shelf ideas match "revisit ...": ask which (no AI call was made)
      state.chat.pop();
      saveChat();
      [...els.messages.querySelectorAll(".msg-user")].pop()?.remove();
      showIdeaChoice(text, res.needs_choice);
      return;
    }
    if (res.brainstorm) await setProject("");  // brainstorm = no project attached
    if (res.conversation_id) state.conversationId = res.conversation_id;
    if (res.analysis && res.routing) renderAnalysis(res.analysis, res.routing, res.rerun ? "auto" : state.mode);
    const reasons = Object.fromEntries(res.routing.map((r) => [r.id, r.reason]));
    // a.content = answer text plus its web sources (the server adds them, so they are saved too).
    const toMsg = (a) => ({ role: "assistant", id: a.id, speaker: a.display_name, content: a.content ?? a.text ?? "",
      error: a.error, reason: reasons[a.id], proposals: a.proposals || [], mid: a.message_id });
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
    if (res.answers.some((a) => a.proposals?.length)) loadNotes();
    if (state.storage && res.saved === false && !res.brainstorm && !res.notice) {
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
  archivedNote = "";
  updateModeLabel();
  saveChat();
  clearMessages();
  markActiveHistory();
}
document.getElementById("new-chat").addEventListener("click", newChat);
// ---------- projects: header switcher ----------
async function loadProjects() {
  if (!state.projectsReady) return;
  try {
    state.projects = (await api("/api/projects")).projects;
  } catch { state.projects = []; }
  if (state.projectId && !state.projects.some((p) => p.id === state.projectId)) state.projectId = "";
  renderSwitcher();
}

function renderSwitcher() {
  els.switcher.hidden = !state.projectsReady;
  els.switcher.innerHTML = '<option value="">Brainstorm (no project)</option>' +
    state.projects.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`).join("") +
    '<option value="__new">＋ New project…</option>';
  els.switcher.value = state.projectId;
}

async function setProject(id) {
  state.projectId = id || "";
  storageSet(sessionStorage, PROJECT_KEY, state.projectId);
  if (els.switcher.options.length) els.switcher.value = state.projectId;
  updateModeLabel();
  loadNotes();
}

els.switcher.addEventListener("change", async () => {
  if (els.switcher.value === "__new") {
    const name = (prompt("Name for the new project:") || "").trim();
    els.switcher.value = state.projectId;
    if (!name) return;
    try {
      const { project } = await api("/api/projects", { method: "POST", body: { name } });
      await loadProjects();
      await setProject(project.id);
    } catch (err) { alert(err.message); }
    return;
  }
  archivedNote = "";
  await setProject(els.switcher.value);
});

// ---------- right column: notes for the active project, and the ideas shelf ----------
const notesBox = document.getElementById("notes-box");
const ideasBox = document.getElementById("ideas-box");

async function loadNotes() {
  if (!state.projectsReady) { document.getElementById("notes-block").hidden = true; return; }
  if (!state.projectId) {
    notesBox.innerHTML = '<p class="muted small">Brainstorm mode: no project attached, so nobody sees a project file. Pick a project in the header to keep notes for it.</p>';
    return;
  }
  try {
    const { project, pending } = await api(`/api/projects/${encodeURIComponent(state.projectId)}`);
    mountNotes(notesBox, project, pending, () => {});
  } catch (err) { notesBox.innerHTML = `<p class="error small">${escapeHtml(err.message)}</p>`; }
}

async function loadIdeas() {
  const block = document.getElementById("ideas-block");
  block.hidden = !state.projectsReady;
  if (!state.projectsReady) return;
  try {
    const { ideas } = await api("/api/ideas");
    ideasBox.innerHTML = ideas.length ? `<ul class="idea-list">${ideas.slice(0, 8).map((i) => `
      <li data-id="${escapeHtml(i.id)}"><span class="idea-title">${escapeHtml(i.title)}</span>
        ${i.status === "promoted" ? '<span class="tag">Project</span>' : ""}
        <span class="idea-actions"><button type="button" class="btn btn-ghost btn-sm" data-act="revisit">Revisit</button>
        ${i.status === "promoted" ? "" : '<button type="button" class="btn btn-ghost btn-sm" data-act="promote">Promote</button>'}</span></li>`).join("")}</ul>
      ${ideas.length > 8 ? `<p class="small muted">${ideas.length - 8} more on the Ideas page.</p>` : ""}`
      : '<p class="muted small">Nothing saved yet. Use "Save to ideas" under any answer, or on Jonas\'s Notebook.</p>';
  } catch (err) { ideasBox.innerHTML = `<p class="error small">${escapeHtml(err.message)}</p>`; }
}

ideasBox.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  const li = e.target.closest("li[data-id]");
  if (!btn || !li) return;
  const title = li.querySelector(".idea-title").textContent;
  if (btn.dataset.act === "revisit") { submitMessage(`Let's revisit ${title}`, { ideaId: li.dataset.id }); return; }
  btn.disabled = true;
  try {
    const { proposal } = await api("/api/promote", { method: "POST", body: { idea_id: li.dataset.id } });
    showDraftInChat(proposal);
  } catch (err) { alert(err.message); } finally { btn.disabled = false; }
});

// ---------- message actions: save to ideas, promote to project ----------
function messageActions(m) {
  if (!state.projectsReady || !m.mid || m.error) return "";
  return `<div class="msg-actions">
    <button type="button" class="btn btn-ghost btn-sm" data-act="idea">Save to ideas</button>
    ${state.conversationId ? '<button type="button" class="btn btn-ghost btn-sm" data-act="promote">Promote to project</button>' : ""}
    <span class="small muted msg-action-status" role="status"></span></div>`;
}

function bindMessageActions(div, m) {
  const bar = div.querySelector(".msg-actions");
  if (!bar) return;
  const status = bar.querySelector(".msg-action-status");
  bar.addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-act]");
    if (!btn) return;
    btn.disabled = true;
    status.textContent = "";
    try {
      if (btn.dataset.act === "idea") {
        const r = await api(`/api/ideas/from-message/${encodeURIComponent(m.mid)}`, { method: "POST" });
        status.textContent = r.existing ? "Already on your shelf." : "✓ Saved to your ideas shelf.";
        loadIdeas();
      } else {
        status.textContent = "Amara is drafting a project…";
        const { proposal } = await api("/api/promote", { method: "POST", body: { conversation_id: state.conversationId } });
        status.textContent = "";
        const slot = div.querySelector(".draft-slot");
        slot.innerHTML = draftCardHtml(proposal);
        bindDraftCards(slot, onPromoted);
      }
    } catch (err) { status.textContent = err.message; } finally { btn.disabled = false; }
  });
}

async function onPromoted(kind, proposal, project) {
  if (proposal.status !== "approved" || !project) return;
  await loadProjects();
  await setProject(project.id);   // the chat is now attached to the new project
  loadIdeas();
}

function showDraftInChat(proposal) {
  els.empty.hidden = true;
  const div = document.createElement("div");
  div.className = "msg msg-advisor";
  div.innerHTML = `${avatar("orchestrator")}<div class="card"><div class="card-body">${draftCardHtml(proposal)}</div></div>`;
  els.messages.appendChild(div);
  bindDraftCards(div, onPromoted);
  div.scrollIntoView({ behavior: "smooth", block: "end" });
}

// "revisit ..." matched several ideas: show them as buttons (no AI call yet).
function showIdeaChoice(text, choice) {
  const div = document.createElement("div");
  div.className = "msg msg-advisor";
  div.innerHTML = `${avatar("orchestrator")}<div class="card"><div class="card-body"><p>${escapeHtml(choice.message)}</p>
    <div class="choices">${choice.options.map((o) => `<button type="button" class="btn btn-ghost" data-id="${escapeHtml(o.id)}">
      <strong>${escapeHtml(o.title)}</strong><span class="muted small">${escapeHtml(o.summary)}</span></button>`).join("")}</div></div></div>`;
  els.messages.appendChild(div);
  div.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-id]");
    if (!b) return;
    div.remove();
    submitMessage(text, { ideaId: b.dataset.id });
  });
  div.scrollIntoView({ behavior: "smooth", block: "end" });
}

document.getElementById("brainstorm-btn").addEventListener("click", () => submitMessage("brainstorm"));

setupGate(async () => {
  try {
    const { experts, storage, projects } = await api("/api/experts");
    state.experts = Object.fromEntries(experts.map((e) => [e.id, e]));
    state.storage = !!storage;
    state.projectsReady = !!projects;
    hist.toggle.hidden = !state.storage;
    renderStrip();
    await loadProjects();
    updateModeLabel();
    loadNotes();
    loadIdeas();
    if (!els.messages.querySelector(".msg")) await loadChat();
  } catch (err) {
    els.modeLabel.textContent = err.message;
  }
});
