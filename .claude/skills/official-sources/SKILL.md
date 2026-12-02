---
name: official-sources
description: Where the curated official links live and how to cite them. Use when an agent needs to cite documentation, add a source to a knowledge folder, or check that a claim comes from an official page.
---

# Official sources

- Master list: [docs/resources.md](../../../docs/resources.md). It is also the source for the app's Resources page.
- Per-agent lists: `knowledge/<agent-id>/sources.md` (links + what each covers) and `knowledge/<agent-id>/notes.md` (key facts, each with its source URL).

Rules:
1. Cite only URLs that appear in `docs/resources.md` or in your own `knowledge/<id>/sources.md`.
2. Prefer the platform owner's page (Apple, Google, spaCy, NLTK, Vercel, Anthropic) over blogs.
3. Case studies (`docs/06-case-studies.md`) are examples, not rules; say so when citing them.
4. To add a new source: add it to `docs/resources.md` first, then to the relevant `sources.md`, then fetch it and add facts to `notes.md` with the URL on each bullet.
