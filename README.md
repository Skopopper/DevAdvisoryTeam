# SkoDevTeam
_The repo is still named DevAdvisoryTeam._

An AI advisory team that takes a non-coding founder from app idea to launch and beyond. CAI2300C NLP final project.

**Live app:** https://dev-advisory-team.vercel.app (password-protected)

## What it does
The founder (a CEO / "ideas person" whose apps are built with AI coding tools) asks a question in a chat. Every message is analyzed with NLTK and spaCy, the analysis picks the right advisors, and each advisor answers with short, concrete next steps that cite official sources.

## NLP pipeline (`advisor/nlp.py`)
- **NLTK:** tokens, sentences, stopword removal, top keywords (`FreqDist`), and VADER sentiment (compound score and positive/neutral/negative label).
- **spaCy (`en_core_web_sm`):** entities, noun chunks and lemmas. An **EntityRuler** (`advisor/patterns.jsonl`) adds app-dev labels such as `PROG_LANG` (Swift, Kotlin, Dart), `PLATFORM`, `FRAMEWORK`, `STORE`, `BACKEND`, `AI_TOOL`, `AD_NETWORK`, `PAYMENTS`, `PRIVACY_FW`, `SOCIAL` and `BIZ`.
- **Analysis panel:** the UI shows routing, sentiment, entities, keywords, noun chunks and tokens for every message.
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
- **Whole team:** the routed advisors write brief input, and Amara merges it into one plan; each advisor's input is in a collapsed section under the plan.
- **Single advisor:** pick Amara, any stage advisor, or Jonas directly.

## Memory and pages (v2)
The app is **owner-only**: only `APP_PASSWORD` logs in (the v1 guest key is gone).
- **Project** (`project.html`): one project file with the app idea, current stage (1–8), next milestone, deadlines and key decisions. Amara reads it on every request she answers. She never saves it herself: when a chat implies a change she proposes one (field, old → new), shown as a card with **Approve / Edit / Dismiss**. Only approved changes are saved. You can also edit the file directly on this page.
- **Chat history:** every chat (messages, mode, timestamps) is saved to the database. **History** lists past chats; reopen and continue any of them on any device, or delete one. Advisors still get only the last 6 messages.
- **Notebook** (`notebook.html`): Jonas's top 3 memes and internet trends per run (title, why it's trending, source links), each marked *new* or *still trending* against his last 3 entries. Runs on a schedule (Sun and Wed) or with **Run Now**. Source links are kept only if they came from that run's web search.
- **Storage (`advisor/storage.py`):** Postgres when `DATABASE_URL` (or `POSTGRES_URL`) is set (Neon via the Vercel Marketplace), otherwise a local SQLite file in `.data/` (gitignored). Tables are created automatically.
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
- `pytest -q`: **85 tests** (pytest counts each parametrized case), no API calls. `tests/test_core.py`: NLP output, EntityRuler labels, routing (including Jonas on memes/trending), agent loading, web-search request shape, team mode, owner-only password gate. `tests/test_v2.py`: storage on SQLite, memory proposals and approval, chat history, Notebook entries, cron auth (right, wrong, missing secret), owner-only v2 routes. Each test gets its own temporary SQLite file.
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
