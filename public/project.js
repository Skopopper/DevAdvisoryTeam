// Project page: view and edit the project file Amara reads, and approve her pending suggestions.
const form = document.getElementById("project-form");
const msg = document.getElementById("project-msg");
const updated = document.getElementById("updated");
const pendingBox = document.getElementById("pending");
const pendingList = document.getElementById("pending-list");

const lines = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);

function fill(project) {
  form.elements.app_idea.value = project.app_idea || "";
  form.elements.stage.value = project.stage ?? "";
  form.elements.next_milestone.value = project.next_milestone || "";
  form.elements.deadlines.value = (project.deadlines || []).join("\n");
  form.elements.key_decisions.value = (project.key_decisions || []).join("\n");
  updated.textContent = project.updated_at ? `Last updated ${fmtDate(project.updated_at)}` : "Not saved yet";
}

function showPending(list) {
  pendingBox.hidden = !list.length;
  pendingList.innerHTML = list.map(proposalHtml).join("");
  bindProposals(pendingList, (p, project) => { if (project) fill(project); });
}

async function load() {
  try {
    const { project, stages, pending } = await api("/api/project");
    form.elements.stage.innerHTML = '<option value="">Not set</option>' +
      Object.entries(stages).map(([n, name]) => `<option value="${n}">${n} – ${escapeHtml(name)}</option>`).join("");
    fill(project);
    showPending(pending);
    form.hidden = false;
  } catch (err) {
    msg.textContent = err.message;
  }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  msg.textContent = "";
  const btn = form.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    const stage = form.elements.stage.value;
    const { project } = await api("/api/project", { method: "PUT", body: {
      app_idea: form.elements.app_idea.value.trim(),
      stage: stage ? Number(stage) : null,
      next_milestone: form.elements.next_milestone.value.trim(),
      deadlines: lines(form.elements.deadlines.value),
      key_decisions: lines(form.elements.key_decisions.value),
    } });
    fill(project);
    updated.textContent = `Saved · ${updated.textContent}`;
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

setupGate(load);
