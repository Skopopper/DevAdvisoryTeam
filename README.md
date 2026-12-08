# SkoDevTeam
_The repo is still named DevAdvisoryTeam._

An AI advisory team that takes a non-coding founder from app idea to launch and beyond. CAI2300C NLP final project.

**Live app:** https://skodevteam.vercel.app (password-protected)

## What it does
The founder (a CEO / "ideas person" whose apps are built with AI coding tools) asks a question in a chat. Every message is analyzed with NLTK and spaCy, the analysis picks the right advisors, and each advisor answers with short, concrete next steps that cite official sources.

## NLP pipeline (`advisor/nlp.py`)
- **NLTK:** tokens, sentences, stopword removal, top keywords (`FreqDist`), and VADER sentiment (compound score and positive/neutral/negative label).
- **spaCy (`en_core_web_sm`):** entities, noun chunks and lemmas. An **EntityRuler** (`advisor/patterns.jsonl`) adds app-dev labels such as `PROG_LANG` (Swift, Kotlin, Dart), `PLATFORM`, `FRAMEWORK`, `STORE`, `BACKEND`, `AI_TOOL`, `AD_NETWORK`, `PAYMENTS`, `PRIVACY_FW`, `SOCIAL` and `BIZ`.
- **"Why these advisors?":** a collapsed line under the chat that expands to the routing reason and the sentiment. The full analysis (tokens, entities, keywords) is still computed for every message and served by `/api/analyze`; the UI just no longer gives it a big panel.
- **Routing (`advisor/router.py`, rules in `advisor/routing_rules.json`):** entity ids and keyword matches add up to a score per advisor. At most 3 advisors are picked. "Meme" and "trending" bring in Jonas, the trends scout. Planning questions ("where do I start", "what's next") and questions with no signal go to Amara alone. Negative sentiment makes advisors acknowledge the frustration first.

## The team (`.claude/agents/`, details in [docs/expert-roster.md](docs/expert-roster.md))
| Stage | Agent | Role |
|---|---|---|
| — | Amara (`orchestrator`) | Chief of Staff / PM: routes, merges team answers, tracks stage, next milestone and deadline |
| 1 | Ingrid (`idea-validation`) | Idea validation, market research, MVP scope |
| 2 | Priya (`product-designer`) | UI/UX, onboarding, accessibility |
| 3 | Diego (`build-lead`) | Vibe-coding lead: AI tools, stack, checking results |
| 4 | Kwame (`release-compliance`) | Testing, app review, privacy |
| 5 | Leila (`growth-advisor`) | Launch, marketing, copywriting, ASO |
| 6 | Hyun-woo (`revenue-advisor`) | Pricing, subscriptions, ads (eCPM, mediation, ATT), analytics |
| 7 | Rahim (`retention-support`) | Retention, reviews, support |
| 8 | Elif (`business-ops`) | LLC, contracts, taxes, store payouts |
| — | Jonas (`trend-scout`) | Memes and internet-trends scout via Claude's web search tool (max 3 searches). Routed on "meme"/"trending" or picked directly; keeps Jonas's Notebook |

Dev agents for Claude Code: Mateus (`nltk-expert`), Yuki (`spacy-expert`) and Aroha (`agent-builder`). The app loads every prompt from these agent files, plus shared skills in `.claude/skills/`.

## Modes
- **Auto:** the analysis routes the question to up to 3 advisors.
- **Talk to someone by name:** start a message with a first name ("Amara, ...", "Amara: ...", "@Amara ...", "Hey Amara, ...", or "Amara and Ingrid, ...") and those advisors answer, with keyword routing skipped; the "why these advisors?" line says "addressed by name". Only a name at the start counts: "why did Diego take it?" routes normally. Works in Auto and Whole team; in single-advisor mode the advisor you picked answers.
- **Numbered replies, paired in code:** reply by number ("3) This should be a button, not a page"; `1.`, `1:`, `a)` and several numbers on one line work too) to the numbered list in the last advisor reply, and before any advisor sees it the app pairs each number with that list item: "Item 3 of your last reply: '<item>'. Skope's answer: '<your text>'." The advisor labels each answer with the item's own title from the list ("3 (Settings screen): ..."). This happens for every list with at least 2 items, with or without owners, and in every mode. A list without owners goes to the advisor you name at the start, otherwise the advisor who wrote it, otherwise normal routing. A number with no matching item gets one short question instead of a guess; if a number fits more than one list in that reply, the app asks which item you meant (no AI call). Advisors number only one list per answer to keep this unambiguous.
- **Numbered replies to owner lists:** Amara's plans (and any list that assigns tasks) start each item with an owner: `1. **Priya:** …`, `3. **Skope:** …`. Reply with numbers ("1) Proceed with brief  2) Proceed with draft  3) Done"; `1.`, `1:` and `a)` work too) and each number goes to the owner of that item in the last advisor reply. Each advisor sees only its own items (the list item plus your answer) and the normal history, answers only those, and says which item it took ("1 (design brief): …"). Your own items go to Amara, who acknowledges them in a line. The reason under each answer reads "answering item 2 of Amara's list". A number with no matching item, or an item without a readable owner, isn't guessed: it's routed by keywords, or the advisor asks one short question. More owners than the 3-advisor cap gets a one-line note naming the items not sent. A name at the start still wins, rerun is unchanged, a single-advisor pick still answers everything, and numbered replies are never merged into a team plan.
- **Your name:** advisors always call you **Skope** when they address you or give you a task, never "You" or "the user" (old lists that say "You:" are still understood). Chat history is sent to them labelled "Skope:".
- **Rerun:** send just "rerun", "rerun that", "rerun on Auto", "run that again" or "redo that" to re-send your previous message in this chat through Auto routing ("Amara, rerun that" sends it to Amara). The command's own words are not routed, a longer message that merely contains "rerun" is a normal message, and with no previous message you get a one-line note. The chat history saves the command as you typed it.
- **Whole team:** the routed advisors write brief input, and Amara merges it into one plan; each advisor's input is in a collapsed section under the plan.
- **Single advisor:** pick Amara, any stage advisor, or Jonas directly.
- **Answer length:** answers lead with the answer and aim for about 100-150 words. When several advisors answer, each is told who else is answering so they don't repeat each other (one line like "Ingrid owns that" at most). Ask to "go deeper", "expand", "elaborate" or for "more detail" and that reply can run to about 400 words. Each advisor's call is capped at 1500 tokens (2500 for a go-deeper reply, since thinking counts toward the cap); if an answer still hits the cap it ends with "(Answer cut off at the length limit.)". Amara's "Where you are / Next milestone / By when" block is never shortened.

## Memory and pages (v2)
The app is **owner-only**: only `APP_PASSWORD` logs in (the v1 guest key is gone).
- **Projects** (`project.html`, header switcher on the chat page): any number of projects, each with a name, app idea, stage (1–8), next milestone, deadlines, key decisions and notes. Every field, including the name, is editable. **Archive** (with a confirmation) hides a project but keeps its chats; **Restore** brings it back. There is no delete yet. Chats link to a project by id, so renaming never breaks the link. Amara reads **only the active project's** file plus its organized notes, and only when what you ask is about the project. She never saves it herself: when a chat implies a change she proposes one (field, old → new), shown as a card with **Approve / Edit / Dismiss**.
- **Brainstorm mode (the default for a new session):** no project is attached, so no project file goes to Amara or any advisor. Type `brainstorm` (or press the **Brainstorm** button) and Jonas shows his 3 newest saved notebook items. That check-in makes no web search and no AI call.
- **Ideas shelf** (`ideas.html` and the chat's right column): save a Jonas trend or any chat answer ("Save to ideas"). The shelf is never sent to the team by default. Type `revisit` plus an idea's name and the server finds it with a plain database search (no extra AI call) and gives only that idea to Amara. If several match you pick one.
- **Promote to project:** a button on any answer or shelf idea. Amara drafts a project file (name, idea, stage, milestone, deadlines, decisions) as an editable card; approving creates the project and attaches the chat to it. Dismissing creates nothing.
- **Link reading:** paste an `http(s)` link and the agents answering that message can read the page with Claude's web fetch tool (max 2 fetches, about 20,000 tokens of page text each, no beta header). No link means no tool and no extra cost; Notebook runs never fetch. If a page can't be read (error, login wall, JavaScript-only site) the answer says so and asks you to paste the text. Page text is treated as untrusted data, never as instructions, and nothing from a page is saved without your approval card.
- **Notes:** each project has a raw Notes box that Amara never reads. **Tidy notes** (suggested once notes pass about 3,000 characters) has Amara draft a compact organized version (capped at 1,500 characters) plus suggested deadlines and decisions. Only on approval does it replace the old organized version; the raw text and the old version are archived, never deleted, and viewable. Only the organized version goes into Amara's context. Promote and Tidy notes are the only extra AI calls in this version.
- **Chat history:** every chat (messages, mode, timestamps) is saved to the database. **History** lists past chats; reopen and continue any of them on any device, or delete one. Advisors still get only the last 6 messages.
- **Notebook** (`notebook.html`): a flat list, one item per trend, newest first (date, title, why it's trending, sources, scheduled or manual, *new* or *still trending*), each with **Save to ideas shelf**. Runs on a schedule (Sun and Wed) or with **Fresh run** (the only paid button). Source links are kept only if they came from that run's web search. Entries from before this version stay in the database but are not shown or copied.
- **Storage (`advisor/storage.py`):** Postgres when `DATABASE_URL` (or `POSTGRES_URL`) is set (Neon via the Vercel Marketplace), otherwise a local SQLite file in `.data/` (gitignored). Tables are created automatically. The phase A step (projects, notes archive, ideas, flat notebook items, and nullable `project_id` / `kind` columns) runs in one transaction that rolls back if anything fails, is safe to run twice, copies and deletes nothing, and on failure logs an error and leaves the app running on the old tables (chat and History keep working; Projects, Ideas and the Notebook answer 503).
- **Scheduled Jonas:** a Vercel cron calls `/api/cron/jonas` at `0 10 * * 0,3`, Sundays and Wednesdays at 10:00 **UTC** (5 am EST). On Hobby it fires anytime within that hour, and crons run **only on the production deployment**. The route only runs with `Authorization: Bearer <CRON_SECRET>`.

## Knowledge folders
Each agent has `knowledge/<id>/sources.md` (official pages and what they cover) and `notes.md` (facts fetched from those pages, with the source URL on every bullet). The notes are added to the agent's system prompt. All links are also collected in [docs/resources.md](docs/resources.md), which feeds the app's Resources page.

## Tech stack
- **Frontend:** plain HTML, CSS and JavaScript in `public/`.
- **Backend:** FastAPI (`api/index.py`) running as a Python function on Vercel.
- **LLM:** Claude API, model `claude-haiku-5-5`. The API key stays server-side.
- **Database:** Neon Postgres in production (`psycopg`), SQLite locally and in tests.
- **Scheduler:** Vercel cron (`vercel.json`), function `maxDuration` 300 s.

## Run locally
```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env    # add your own ANTHROPIC_API_KEY and APP_PASSWORD; leave DATABASE_URL empty for SQLite
uvicorn api.index:app --reload --env-file .env    # http://127.0.0.1:8000
```
Full setup, Vercel and troubleshooting: [docs/07-local-dev.md](docs/07-local-dev.md).

## Environment variables
| Variable | Where | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | local + Vercel | Claude API key |
| `APP_PASSWORD` | local + Vercel | The only login (owner only) |
| `DATABASE_URL` | Vercel (set by the Neon integration) | Postgres for memory, history and the Notebook. Empty locally = SQLite |
| `CRON_SECRET` | Vercel | Secret the cron sends as `Authorization: Bearer …`; redeploy after setting it |
| `MAX_EXPERTS` | optional | 1–3 advisors per question (default 3) |

Deployment steps for the database and cron: [docs/03-vercel-deployment.md](docs/03-vercel-deployment.md).

## Tests
- `pytest -q`: **312 tests** (pytest counts each parametrized case), no API calls. `tests/test_core.py`: NLP output, EntityRuler labels, routing (including Jonas on memes/trending), agent loading, web-search request shape, team mode, owner-only password gate. `tests/test_v2.py`: storage on SQLite, memory proposals and approval (per project), chat history, Notebook entries, cron auth (right, wrong, missing secret), owner-only routes. `tests/test_fetch.py`: link reading (the web fetch tool is attached only when the message has a link, with its limits; never in Notebook runs; error results and mixed search/fetch blocks parse cleanly; no proposals or ideas from page text). `tests/test_numbered.py`: every number paired with its list item in code (Priya's screen list, where 3 pairs with "Settings screen"; several numbers on one line; a number with no item; a number that fits two lists; titles; the writer, a named advisor or a picked advisor answering), numbered replies routed item by item (the reported example, one advisor owning two items, an old "You:" list, Skope items from another advisor's list, a number with no item, owners over the cap, no list, name-at-start and rerun still win, single-advisor and team modes) and the Skope naming rule (fails if any agent prompt, skill or template uses "You" as the founder's label). `tests/test_addressing.py`: name addressing at the start only (single and multiple names, a name later does nothing, single-advisor mode unchanged) and rerun (previous message through Auto routing, named rerun, a long message with "rerun" is not one, no previous message). `tests/test_length.py`: the 1500-token advisor caps (2500 on go deeper), the length and no-repeat rules in every prompt, go-deeper wording, and the "also answering" note. `tests/test_phase_a.py`: the non-destructive and idempotent schema step (and its rollback), projects and archive, brainstorm mode and the check-in making no AI or search call, the flat notebook, the ideas shelf and "revisit", promote, notes archive and tidy approval, the compact-notes cap. Each test gets its own temporary SQLite file.
- `python scripts/run_routing_tests.py`: routing test set, **50/50 pass** (original #1–45: 45/45; Jonas additions #46–50: 5/5), **98% precision** (55 of 56 routed advisors expected). See [docs/08-routing-test-set.md](docs/08-routing-test-set.md).

## Docs
- [docs/README.md](docs/README.md): index of the research docs
- [01-nltk.md](docs/01-nltk.md): NLTK for analyzing a user's question
- [02-spacy.md](docs/02-spacy.md): spaCy and the EntityRuler
- [03-vercel-deployment.md](docs/03-vercel-deployment.md): deploying on Vercel
- [04-claude-api.md](docs/04-claude-api.md): calling the Claude API, web search, cost controls
- [05-expert-roles.md](docs/05-expert-roles.md): expert roles researched for the team
- [06-case-studies.md](docs/06-case-studies.md): case studies of solo app developers
- [07-local-dev.md](docs/07-local-dev.md): running and testing locally
- [08-routing-test-set.md](docs/08-routing-test-set.md): routing test set and results
- [expert-roster.md](docs/expert-roster.md): the agents, modes and how the app loads them
- [resources.md](docs/resources.md): every official source used
- [routing-test-set.json](docs/routing-test-set.json): machine-readable test set
