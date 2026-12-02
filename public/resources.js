setupGate(async () => {
  const box = document.getElementById("resources");
  try {
    const { sections } = await api("/api/resources");
    box.innerHTML = sections.map((s) => `
      <section class="resource-card">
        <h2>${escapeHtml(s.title)}</h2>
        <ul>${s.links.map((l) => `
          <li><a href="${escapeHtml(l.url)}" target="_blank" rel="noopener">${escapeHtml(l.title)}</a>
          <span class="muted small">${escapeHtml(new URL(l.url).hostname.replace(/^www\./, ""))}</span></li>`).join("")}
        </ul>
      </section>`).join("");
  } catch (err) {
    box.innerHTML = `<p class="error">${escapeHtml(err.message)}</p>`;
  }
});
