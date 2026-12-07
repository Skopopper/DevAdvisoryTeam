// Jonas's Notebook: one item per trend, newest first, each with "Save to ideas shelf".
// Fresh run = a live web-search run (about a minute).
const box = document.getElementById("entries");
const note = document.getElementById("notebook-msg");
const runBtn = document.getElementById("run-now");

// Link text = site name; a second link to the same site gets " (2)".
function sourceLinks(urls) {
  const seen = {};
  return urls.map((u) => {
    let host = u; try { host = new URL(u).hostname.replace(/^www\./, ""); } catch { /* keep */ }
    seen[host] = (seen[host] || 0) + 1;
    const label = seen[host] > 1 ? `${host} (${seen[host]})` : host;
    return `<li><a href="${escapeHtml(u)}" target="_blank" rel="noopener">${escapeHtml(label)}</a></li>`;
  }).join("");
}

function itemHtml(t) {
  const when = fmtDate(t.created_at, { weekday: "short", year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  return `<article class="entry" data-id="${escapeHtml(t.id)}">
    <header class="entry-head">
      <h2>${escapeHtml(t.title)}</h2>
      <span class="status status-${t.status === "new" ? "new" : "still"}">${escapeHtml(t.status)}</span>
    </header>
    <p class="muted small">${escapeHtml(when)} · <span class="tag">${t.trigger === "scheduled" ? "Scheduled" : "Manual"}</span></p>
    <p>${escapeHtml(t.why)}</p>
    <ul class="trend-sources">${sourceLinks(t.sources)}</ul>
    <div class="proposal-actions">
      <button type="button" class="btn btn-ghost btn-sm" data-act="idea">Save to ideas shelf</button>
      <span class="small muted idea-status" role="status"></span></div>
  </article>`;
}

async function load() {
  try {
    const { items } = await api("/api/notebook");
    box.innerHTML = items.length ? items.map(itemHtml).join("")
      : '<p class="muted">No items yet. Press Fresh run, or wait for the next scheduled run.</p>';
  } catch (err) {
    box.innerHTML = `<p class="error">${escapeHtml(err.message)}</p>`;
    runBtn.disabled = true;
  }
}

box.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act=idea]");
  const card = e.target.closest("article[data-id]");
  if (!btn || !card) return;
  const status = card.querySelector(".idea-status");
  btn.disabled = true;
  try {
    const r = await api(`/api/ideas/from-notebook/${encodeURIComponent(card.dataset.id)}`, { method: "POST" });
    status.innerHTML = r.existing ? 'Already on your shelf. <a href="ideas.html">Open</a>' : '✓ Saved. <a href="ideas.html">Open the shelf</a>';
  } catch (err) { status.textContent = err.message; btn.disabled = false; }
});

runBtn.addEventListener("click", async () => {
  runBtn.disabled = true;
  note.textContent = "Jonas is searching the web… this can take a minute.";
  try {
    await api("/api/notebook/run", { method: "POST" });
    note.textContent = "Fresh run done: new items added.";
    await load();
  } catch (err) {
    note.textContent = err.message;
  } finally {
    runBtn.disabled = false;
  }
});

setupGate(load);
