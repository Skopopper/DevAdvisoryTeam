// Ideas page: the shelf, newest first. Promote to project (Amara drafts it; you approve), or remove from the shelf.
const list = document.getElementById("ideas-list");
const msg = document.getElementById("ideas-msg");

function ideaHtml(i) {
  const from = i.source === "jonas" ? "From Jonas's Notebook" : "From a chat";
  return `<article class="entry" data-id="${escapeHtml(i.id)}">
    <header class="entry-head"><h2>${escapeHtml(i.title)}</h2>
      <span class="tag">${i.status === "promoted" ? "Now a project" : escapeHtml(from)}</span></header>
    <p class="idea-summary">${renderMarkdown(i.summary || "")}</p>
    <p class="muted small">Saved ${escapeHtml(fmtDate(i.created_at))}</p>
    <div class="proposal-actions">
      ${i.status === "promoted" ? "" : '<button type="button" class="btn btn-primary btn-sm" data-act="promote">Promote to project</button>'}
      <button type="button" class="btn btn-ghost btn-sm" data-act="remove">Remove from shelf</button>
      <span class="small muted idea-status" role="status"></span></div>
    <div class="draft-slot"></div>
  </article>`;
}

async function load() {
  try {
    const { ideas } = await api("/api/ideas");
    list.innerHTML = ideas.length ? ideas.map(ideaHtml).join("")
      : '<p class="muted">Nothing here yet. Save an answer from the chat, or a trend from Jonas\'s Notebook.</p>';
  } catch (err) {
    list.innerHTML = "";
    msg.textContent = err.message;
  }
}

list.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  const card = e.target.closest("article[data-id]");
  if (!btn || !card) return;
  const status = card.querySelector(".idea-status");
  btn.disabled = true;
  status.textContent = "";
  try {
    if (btn.dataset.act === "remove") {
      if (!confirm("Remove this idea from the shelf? Chats and projects are not affected.")) return;
      await api(`/api/ideas/${encodeURIComponent(card.dataset.id)}`, { method: "PUT", body: { status: "dropped" } });
      card.remove();
    } else {
      status.textContent = "Amara is drafting a project…";
      const { proposal } = await api("/api/promote", { method: "POST", body: { idea_id: card.dataset.id } });
      status.textContent = "";
      const slot = card.querySelector(".draft-slot");
      slot.innerHTML = draftCardHtml(proposal);
      bindDraftCards(slot, (kind, p, project) => {
        if (p.status === "approved" && project) {
          storageSet(sessionStorage, "dat.project", project.id);
          status.innerHTML = `Open it on the <a href="project.html?id=${encodeURIComponent(project.id)}">Project page</a>.`;
        }
      });
    }
  } catch (err) { status.textContent = err.message; } finally { btn.disabled = false; }
});

setupGate(load);
