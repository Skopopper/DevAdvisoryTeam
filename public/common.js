// Shared helpers: password gate + API calls. The password lives in sessionStorage
// for this tab only and is sent as a header; the server checks it on every request.
// A secret link (?key=...) logs in without typing; the key is verified like a typed
// password and then removed from the address bar.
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

// Reads ?key=... and removes it from the address bar right away (kept: other params, hash).
function takeKeyFromUrl() {
  const url = new URL(window.location.href);
  const key = url.searchParams.get("key");
  if (key === null) return null;
  url.searchParams.delete("key");
  history.replaceState(history.state, "", url.pathname + url.search + url.hash);
  return key;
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

  const key = takeKeyFromUrl();
  if (key) {
    // Secret link: a wrong key falls back to the normal password screen.
    tryLogin(key).then((result) => { if (result !== "ok") lock(); });
  } else if (password) {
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
