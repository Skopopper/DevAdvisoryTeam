// Jonas's Notebook: entries newest first, and Run Now (a live web-search run, about a minute).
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

function entryHtml(e) {
  const when = fmtDate(e.created_at, { weekday: "short", year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  return `<article class="entry">
    <header class="entry-head">
      <h2>${escapeHtml(when)}</h2>
      <span class="tag">${e.trigger === "scheduled" ? "Scheduled" : "Run Now"}</span>
    </header>
    <ol class="trends">${e.trends.map((t) => `
      <li>
        <div class="trend-head"><strong>${escapeHtml(t.title)}</strong>
          <span class="status status-${t.status === "new" ? "new" : "still"}">${escapeHtml(t.status)}</span></div>
        <p>${escapeHtml(t.why)}</p>
        <ul class="trend-sources">${sourceLinks(t.sources)}</ul>
      </li>`).join("")}
    </ol>
  </article>`;
}

async function load() {
  try {
    const { entries } = await api("/api/notebook");
    box.innerHTML = entries.length ? entries.map(entryHtml).join("")
      : '<p class="muted">No entries yet. Press Run Now, or wait for the next scheduled run.</p>';
  } catch (err) {
    box.innerHTML = `<p class="error">${escapeHtml(err.message)}</p>`;
    runBtn.disabled = true;
  }
}

runBtn.addEventListener("click", async () => {
  runBtn.disabled = true;
  note.textContent = "Jonas is searching the web… this can take a minute.";
  try {
    await api("/api/notebook/run", { method: "POST" });
    note.textContent = "New entry added.";
    await load();
  } catch (err) {
    note.textContent = err.message;
  } finally {
    runBtn.disabled = false;
  }
});

setupGate(load);
