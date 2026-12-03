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
