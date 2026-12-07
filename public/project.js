// Project page: pick a project, edit every field (including the name), keep notes, archive or restore.
// There is no delete in this version: archived projects keep their chats and can be restored.
const form = document.getElementById("project-form");
const msg = document.getElementById("project-msg");
const updated = document.getElementById("updated");
const pendingBox = document.getElementById("pending");
const pendingList = document.getElementById("pending-list");
const picker = document.getElementById("project-pick");
const notesCard = document.getElementById("notes-card");
const archivedNote = document.getElementById("archived-note");

let stages = {};
let current = null;   // the project being shown

function fill(project) {
  current = project;
  form.elements.name.value = project.name || "";
  form.elements.app_idea.value = project.app_idea || "";
  form.elements.stage.value = project.stage ?? "";
  form.elements.next_milestone.value = project.next_milestone || "";
  form.elements.deadlines.value = (project.deadlines || []).join("\n");
  form.elements.key_decisions.value = (project.key_decisions || []).join("\n");
  updated.textContent = project.updated_at ? `Last updated ${fmtDate(project.updated_at)}` : "";
  const archived = project.status === "archived";
  archivedNote.hidden = !archived;
  form.querySelectorAll("input, textarea, select, button[type=submit]").forEach((el) => { el.disabled = archived; });
  document.getElementById("archive").hidden = archived;
}

function showPending(list) {
  const fields = list.filter((p) => p.kind === "field" || !p.kind);
  pendingBox.hidden = !fields.length;
  pendingList.innerHTML = fields.map(proposalHtml).join("");
  bindProposals(pendingList, (p, project) => { if (project) fill(project); });
}

async function loadProject(id) {
  msg.textContent = "";
  const { project, pending } = await api(`/api/projects/${encodeURIComponent(id)}`);
  fill(project);
  showPending(pending);
  form.hidden = false;
  notesCard.hidden = project.status === "archived";
  if (!notesCard.hidden) mountNotes(document.getElementById("notes-box"), project, pending, (p) => { current = p; });
  storageSet(sessionStorage, "dat.project", id);
  const url = new URL(location.href);
  url.searchParams.set("id", id);
  history.replaceState(null, "", url.pathname + url.search);
}

async function load(selectId) {
  try {
    const data = await api("/api/projects");
    stages = data.stages;
    form.elements.stage.innerHTML = '<option value="">Not set</option>' +
      Object.entries(stages).map(([n, name]) => `<option value="${n}">${n} – ${escapeHtml(name)}</option>`).join("");
    const opt = (p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`;
    picker.innerHTML = data.projects.map(opt).join("") +
      (data.archived.length ? `<optgroup label="Archived">${data.archived.map(opt).join("")}</optgroup>` : "");
    const all = [...data.projects, ...data.archived];
    document.getElementById("empty-projects").hidden = all.length > 0;
    picker.hidden = !all.length;
    if (!all.length) { form.hidden = true; notesCard.hidden = true; pendingBox.hidden = true; return; }
    const wanted = selectId || new URL(location.href).searchParams.get("id") || storageGet(sessionStorage, "dat.project");
    const id = all.some((p) => p.id === wanted) ? wanted : all[0].id;
    picker.value = id;
    await loadProject(id);
  } catch (err) {
    msg.textContent = err.message;
  }
}

picker.addEventListener("change", () => loadProject(picker.value).catch((err) => { msg.textContent = err.message; }));

document.getElementById("new-project").addEventListener("click", async () => {
  const name = (prompt("Name for the new project:") || "").trim();
  if (!name) return;
  try {
    const { project } = await api("/api/projects", { method: "POST", body: { name } });
    await load(project.id);
  } catch (err) { msg.textContent = err.message; }
});

document.getElementById("archive").addEventListener("click", async () => {
  if (!confirm(`Archive "${current.name}"? Its chats are kept and you can restore it any time.`)) return;
  try {
    await api(`/api/projects/${encodeURIComponent(current.id)}/archive`, { method: "POST" });
    await load(current.id);
  } catch (err) { msg.textContent = err.message; }
});

document.getElementById("restore").addEventListener("click", async () => {
  try {
    await api(`/api/projects/${encodeURIComponent(current.id)}/restore`, { method: "POST" });
    await load(current.id);
  } catch (err) { msg.textContent = err.message; }
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  msg.textContent = "";
  const btn = form.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    const stage = form.elements.stage.value;
    const { project } = await api(`/api/projects/${encodeURIComponent(current.id)}`, { method: "PUT", body: {
      name: form.elements.name.value.trim(),
      app_idea: form.elements.app_idea.value.trim(),
      stage: stage ? Number(stage) : null,
      next_milestone: form.elements.next_milestone.value.trim(),
      deadlines: linesOf(form.elements.deadlines.value),
      key_decisions: linesOf(form.elements.key_decisions.value),
    } });
    fill(project);
    picker.selectedOptions[0].textContent = project.name;
    updated.textContent = `Saved · ${updated.textContent}`;
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

setupGate(() => load());
