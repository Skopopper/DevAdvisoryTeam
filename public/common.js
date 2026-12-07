// Shared helpers: password gate, API calls, dates, and the proposal card.
// The password lives in sessionStorage for this tab only and is sent as a header;
// the server checks it on every request. Owner-only: only APP_PASSWORD logs in.
const PW_KEY = "dat.pw";

function storageGet(store, key) {
  try { return store.getItem(key); } catch { return null; }
}
function storageSet(store, key, value) {
  try { value === null ? store.removeItem(key) : store.setItem(key, value); } catch { /* storage blocked */ }
}

let password = storageGet(sessionStorage, PW_KEY);

async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-App-Password": password || "" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) {
    lock();
    throw new Error("Wrong password");
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.status === 204 ? null : res.json();
}

function lock() {
  password = null;
  storageSet(sessionStorage, PW_KEY, null);
  document.getElementById("login").hidden = false;
  document.getElementById("password").focus();
}

// Old guest links (?key=...) no longer log in; drop the param so it doesn't linger in history.
function dropKeyFromUrl() {
  const url = new URL(window.location.href);
  if (!url.searchParams.has("key")) return;
  url.searchParams.delete("key");
  history.replaceState(history.state, "", url.pathname + url.search + url.hash);
}

// Calls onReady() once a valid password is available.
function setupGate(onReady) {
  const form = document.getElementById("login-form");
  const err = document.getElementById("login-error");

  // Returns "ok", "wrong" or an error message string.
  async function tryLogin(pw) {
    try {
      const res = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: pw }),
      });
      if (res.status === 204) {
        password = pw;
        storageSet(sessionStorage, PW_KEY, pw);
        document.getElementById("login").hidden = true;
        onReady();
        return "ok";
      }
      if (res.status === 401) return "wrong";
      return (await res.json().catch(() => ({}))).detail || `Server error (${res.status}).`;
    } catch {
      return "Could not reach the server.";
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    err.textContent = "";
    const result = await tryLogin(document.getElementById("password").value);
    if (result === "wrong") err.textContent = "Wrong password.";
    else if (result !== "ok") err.textContent = result;
  });
  document.querySelectorAll(".js-lock").forEach((b) => b.addEventListener("click", lock));

  dropKeyFromUrl();
  if (password) {
    onReady();
  } else {
    lock();
  }
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Tiny, safe Markdown subset for advisor answers: headings, lists, bold, italic, code, links.
function renderMarkdown(md) {
  const inline = (t) => escapeHtml(t)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^\w])_([^_]+)_(?=[^\w]|$)/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  const out = [];
  let list = null;
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (const raw of md.split("\n")) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^\s*(\d+)[.)]\s+(.*)/))) {
      if (list !== "ol") { closeList(); out.push("<ol>"); list = "ol"; }
      out.push(`<li>${inline(m[2])}</li>`);
    } else if ((m = line.match(/^\s*[-*•]\s+(.*)/))) {
      if (list !== "ul") { closeList(); out.push("<ul>"); list = "ul"; }
      out.push(`<li>${inline(m[1])}</li>`);
    } else if ((m = line.match(/^#{1,6}\s+(.*)/))) {
      closeList(); out.push(`<h4>${inline(m[1])}</h4>`);
    } else if (line.trim() === "") {
      closeList();
    } else {
      closeList(); out.push(`<p>${inline(line)}</p>`);
    }
  }
  closeList();
  return out.join("");
}

// "2026-12-03T10:04:00+00:00" -> "Dec 3, 2026, 5:04 AM" (local time)
function fmtDate(iso, opts = { dateStyle: "medium", timeStyle: "short" }) {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString(undefined, opts);
}

// ---------- proposed project updates (Amara) ----------
// A card with Approve / Edit / Dismiss. Nothing is saved until Approve.
const STAGE_NAMES = {
  1: "Idea & validation", 2: "Design", 3: "Build with AI", 4: "Test & release",
  5: "Launch & marketing", 6: "Revenue", 7: "After launch", 8: "Business",
};

function proposalEditor(p) {
  if (p.field === "stage") {
    return `<select name="value">${Object.entries(STAGE_NAMES).map(([n, name]) =>
      `<option value="${n}" ${Number(n) === p.new ? "selected" : ""}>${n} – ${escapeHtml(name)}</option>`).join("")}</select>`;
  }
  const v = p.op === "set" ? (p.new ?? "") : (p.item ?? "");
  return p.field === "app_idea"
    ? `<textarea name="value" rows="3" maxlength="1000">${escapeHtml(v)}</textarea>`
    : `<input name="value" maxlength="300" value="${escapeHtml(v)}">`;
}

function proposalStatusText(p) {
  return p.status === "approved" ? "✓ Saved to your project" : p.status === "dismissed" ? "Dismissed" : "";
}

function proposalHtml(p) {
  const pending = p.status === "pending";
  return `<div class="proposal proposal-${p.status}" data-id="${escapeHtml(p.id)}">
    <div class="proposal-head"><span class="tag">Proposed update</span>
      <span class="proposal-summary">${escapeHtml(p.summary)}</span></div>
    <div class="proposal-actions" ${pending ? "" : "hidden"}>
      <button type="button" class="btn btn-primary btn-sm" data-act="approve">Approve</button>
      ${p.op === "remove" ? "" : '<button type="button" class="btn btn-ghost btn-sm" data-act="edit">Edit</button>'}
      <button type="button" class="btn btn-ghost btn-sm" data-act="dismiss">Dismiss</button>
    </div>
    <form class="proposal-edit" hidden>
      <label class="small muted">${escapeHtml(p.label)}${p.op === "add" ? " (item to add)" : ""}</label>
      ${proposalEditor(p)}
      <div class="proposal-actions">
        <button type="submit" class="btn btn-primary btn-sm">Save &amp; approve</button>
        <button type="button" class="btn btn-ghost btn-sm" data-act="cancel">Cancel</button>
      </div>
    </form>
    <p class="proposal-status small" role="status">${proposalStatusText(p)}</p>
  </div>`;
}

function proposalsHtml(list) {
  return list && list.length ? `<div class="proposals">${list.map(proposalHtml).join("")}</div>` : "";
}

// Wires every .proposal inside root. onResolved(proposal, project) runs after approve/dismiss.
function bindProposals(root, onResolved = () => {}) {
  root.querySelectorAll(".proposal:not([data-bound])").forEach((el) => {
    el.dataset.bound = "1";
    const id = el.dataset.id;
    const actions = el.querySelector(".proposal-actions");
    const form = el.querySelector(".proposal-edit");
    const status = el.querySelector(".proposal-status");
    const busy = (on) => el.querySelectorAll("button").forEach((b) => { b.disabled = on; });

    async function resolve(kind, value) {
      busy(true);
      status.textContent = "";
      try {
        const body = kind === "approve" && value !== undefined ? { value } : undefined;
        const res = await api(`/api/proposals/${encodeURIComponent(id)}/${kind}`, { method: "POST", body });
        el.className = `proposal proposal-${res.proposal.status}`;
        el.querySelector(".proposal-summary").textContent = res.proposal.summary;
        actions.hidden = true;
        form.hidden = true;
        status.textContent = proposalStatusText(res.proposal);
        onResolved(res.proposal, res.project);
      } catch (err) {
        status.textContent = err.message;
        busy(false);
      }
    }
    el.addEventListener("click", (e) => {
      const act = e.target.closest("button")?.dataset.act;
      if (act === "approve") resolve("approve");
      else if (act === "dismiss") resolve("dismiss");
      else if (act === "edit") { actions.hidden = true; form.hidden = false; form.elements.value.focus(); }
      else if (act === "cancel") { form.hidden = true; actions.hidden = false; }
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const raw = form.elements.value.value.trim();
      resolve("approve", form.elements.value.tagName === "SELECT" ? Number(raw) : raw);
    });
  });
}

// ---------- phase A: draft cards (promote a chat or idea, tidy notes), notes box ----------
const linesOf = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);
const COMPACT_MAX = 1500;
const TIDY_SUGGEST_AT = 3000;

function stageSelect(value, name = "stage") {
  return `<select name="${name}"><option value="">Not set</option>${Object.entries(STAGE_NAMES).map(([n, label]) =>
    `<option value="${n}" ${Number(n) === value ? "selected" : ""}>${n} – ${escapeHtml(label)}</option>`).join("")}</select>`;
}

// A card with editable fields. Nothing is saved until the button is pressed.
function draftCardHtml(p) {
  const done = p.status !== "pending";
  const status = p.status === "dismissed" ? "Dismissed" : "";
  if (p.kind === "promote") {
    const d = p.draft;
    return `<form class="draft proposal proposal-${p.status}" data-id="${escapeHtml(p.id)}" data-kind="promote">
      <div class="proposal-head"><span class="tag">Draft project</span>
        <span class="small muted">Amara drafted this from your ${p.source?.startsWith("idea") ? "idea" : "chat"}. Edit anything, then create it.</span></div>
      <label class="small">Name</label><input name="name" maxlength="80" required value="${escapeHtml(d.name || "")}">
      <label class="small">App idea</label><textarea name="app_idea" rows="3" maxlength="1000">${escapeHtml(d.app_idea || "")}</textarea>
      <label class="small">Stage</label>${stageSelect(d.stage)}
      <label class="small">Next milestone</label><input name="next_milestone" maxlength="300" value="${escapeHtml(d.next_milestone || "")}">
      <label class="small">Deadlines <span class="muted">one per line</span></label><textarea name="deadlines" rows="3">${escapeHtml((d.deadlines || []).join("\n"))}</textarea>
      <label class="small">Key decisions <span class="muted">one per line</span></label><textarea name="key_decisions" rows="3">${escapeHtml((d.key_decisions || []).join("\n"))}</textarea>
      <div class="proposal-actions" ${done ? "hidden" : ""}>
        <button type="submit" class="btn btn-primary btn-sm">Create project</button>
        <button type="button" class="btn btn-ghost btn-sm" data-act="dismiss">Dismiss</button>
      </div>
      <p class="proposal-status small" role="status">${status}</p></form>`;
  }
  const checks = (name, items) => items.length ? `<fieldset class="draft-checks"><legend class="small">Suggested ${name === "deadlines" ? "deadlines" : "decisions"} to add</legend>${
    items.map((i) => `<label class="check"><input type="checkbox" name="${name}" value="${escapeHtml(i)}" checked> ${escapeHtml(i)}</label>`).join("")}</fieldset>` : "";
  return `<form class="draft proposal proposal-${p.status}" data-id="${escapeHtml(p.id)}" data-kind="tidy">
    <div class="proposal-head"><span class="tag">Tidy notes</span>
      <span class="small muted">Amara's organized version. Only this goes to her; your raw notes are archived, never deleted.</span></div>
    <textarea name="compact" rows="9" maxlength="${COMPACT_MAX}">${escapeHtml(p.compact)}</textarea>
    <div class="small muted"><span class="compact-count">${p.compact.length}</span> / ${COMPACT_MAX}</div>
    ${checks("deadlines", p.deadlines)}${checks("key_decisions", p.key_decisions)}
    <div class="proposal-actions" ${done ? "hidden" : ""}>
      <button type="submit" class="btn btn-primary btn-sm">Replace my notes with this</button>
      <button type="button" class="btn btn-ghost btn-sm" data-act="dismiss">Dismiss</button>
    </div>
    <p class="proposal-status small" role="status">${status}</p></form>`;
}

function draftValue(form) {
  const f = form.elements;
  if (form.dataset.kind === "promote") {
    return { name: f.name.value.trim(), app_idea: f.app_idea.value.trim(), stage: f.stage.value ? Number(f.stage.value) : null,
      next_milestone: f.next_milestone.value.trim(), deadlines: linesOf(f.deadlines.value), key_decisions: linesOf(f.key_decisions.value) };
  }
  const checked = (name) => [...form.querySelectorAll(`input[name=${name}]:checked`)].map((c) => c.value);
  return { compact: f.compact.value.trim(), deadlines: checked("deadlines"), key_decisions: checked("key_decisions") };
}

// onResolved(kind, proposal, project) runs after Create / Replace / Dismiss succeeds.
function bindDraftCards(root, onResolved = () => {}) {
  root.querySelectorAll("form.draft:not([data-bound])").forEach((form) => {
    form.dataset.bound = "1";
    const status = form.querySelector(".proposal-status");
    const actions = form.querySelector(".proposal-actions");
    const busy = (on) => form.querySelectorAll("button").forEach((b) => { b.disabled = on; });
    async function resolve(kind) {
      busy(true);
      status.textContent = "";
      try {
        const res = await api(`/api/proposals/${encodeURIComponent(form.dataset.id)}/${kind}`, { method: "POST",
          body: kind === "approve" ? { value: draftValue(form) } : undefined });
        form.className = `draft proposal proposal-${res.proposal.status}`;
        actions.hidden = true;
        form.querySelectorAll("input, textarea, select").forEach((el) => { el.disabled = true; });
        status.textContent = kind === "dismiss" ? "Dismissed"
          : form.dataset.kind === "promote" ? `✓ Project "${res.project.name}" created` : "✓ Notes replaced. Your raw notes are archived.";
        onResolved(form.dataset.kind, res.proposal, res.project);
      } catch (err) {
        status.textContent = err.message;
        busy(false);
      }
    }
    form.addEventListener("submit", (e) => { e.preventDefault(); resolve("approve"); });
    form.addEventListener("click", (e) => { if (e.target.closest("button")?.dataset.act === "dismiss") resolve("dismiss"); });
    form.addEventListener("input", (e) => {
      if (e.target.name === "compact") form.querySelector(".compact-count").textContent = e.target.value.length;
    });
  });
}

// The raw Notes box of one project. Amara never reads it; "Tidy notes" makes the organized version she does read.
// pending: this project's pending cards (a tidy card is shown). onChange(project) after a save or tidy.
function mountNotes(box, project, pending = [], onChange = () => {}) {
  box.innerHTML = `
    <textarea class="notes-text" rows="8" maxlength="20000" aria-label="Raw notes" placeholder="Your own notes. Amara does not read this box; Tidy notes makes an organized version she can read."></textarea>
    <div class="notes-foot"><span class="small muted notes-count"></span>
      <button type="button" class="btn btn-primary btn-sm" data-act="save">Save notes</button>
      <button type="button" class="btn btn-ghost btn-sm" data-act="tidy">Tidy notes</button></div>
    <p class="small notes-suggest" hidden>Your notes are over ${TIDY_SUGGEST_AT.toLocaleString()} characters. Press <strong>Tidy notes</strong> to get a compact, organized version for Amara.</p>
    <p class="small muted notes-msg" role="status"></p>
    <div class="notes-card"></div>
    <details class="notes-organized" ${project.notes_compact ? "" : "hidden"}><summary class="small">Organized notes (what Amara reads)</summary>
      <pre class="notes-pre"></pre></details>
    <details class="notes-archive"><summary class="small">Archived raw notes</summary><div class="archive-list small muted">Loading…</div></details>`;
  const q = (s) => box.querySelector(s);
  const area = q(".notes-text");
  area.value = project.notes_raw || "";
  q(".notes-pre").textContent = project.notes_compact || "";
  const msg = (t) => { q(".notes-msg").textContent = t; };
  const refreshCount = () => {
    const n = area.value.length;
    q(".notes-count").textContent = `${n.toLocaleString()} characters`;
    q(".notes-suggest").hidden = n < TIDY_SUGGEST_AT;
  };
  refreshCount();
  area.addEventListener("input", refreshCount);

  const card = q(".notes-card");
  const showCard = (p) => {
    card.innerHTML = draftCardHtml(p);
    bindDraftCards(card, async (kind, proposal, updated) => {
      if (proposal.status === "approved" && updated) { onChange(updated); mountNotes(box, updated, [], onChange); }
    });
  };
  const tidy = pending.find((p) => p.kind === "tidy");
  if (tidy) showCard(tidy);

  async function save() {
    const { project: p } = await api(`/api/projects/${encodeURIComponent(project.id)}`, { method: "PUT", body: { notes_raw: area.value } });
    project = p;
    onChange(p);
    return p;
  }
  box.addEventListener("click", async (e) => {
    const act = e.target.closest("button")?.dataset.act;
    if (!act) return;
    const btns = box.querySelectorAll("button[data-act]");
    btns.forEach((b) => { b.disabled = true; });
    try {
      if (act === "save") { await save(); msg("Saved."); }
      if (act === "tidy") {
        if (!area.value.trim()) { msg("Write some notes first."); return; }
        msg("Amara is tidying your notes…");
        await save();
        const { proposal } = await api(`/api/projects/${encodeURIComponent(project.id)}/notes/tidy`, { method: "POST" });
        msg("");
        showCard(proposal);
      }
    } catch (err) { msg(err.message); } finally { btns.forEach((b) => { b.disabled = false; }); }
  });
  q(".notes-archive").addEventListener("toggle", async (e) => {
    if (!e.target.open) return;
    const list = q(".archive-list");
    try {
      const { archive } = await api(`/api/projects/${encodeURIComponent(project.id)}/notes/archive`);
      list.innerHTML = archive.length ? archive.map((a) => `<div class="archive-item">
          <div class="small muted">${escapeHtml(fmtDate(a.archived_at))} · ${a.kind === "raw" ? "raw notes" : "earlier organized version"}</div>
          <pre class="notes-pre">${escapeHtml(a.body)}</pre></div>`).join("") : "Nothing archived yet.";
    } catch (err) { list.textContent = err.message; }
  });
}
