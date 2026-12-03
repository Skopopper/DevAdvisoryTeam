# 7. Running and testing locally on a Mac

## One-time setup
```bash
brew install python@3.13 node          # Vercel supports 3.12 (default), 3.13, 3.14
npm i -g vercel                         # Vercel CLI (only needed for `vercel dev` / deploys)
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt     # app deps (incl. the en_core_web_sm wheel URL) + uvicorn, pytest, httpx
```
`.python-version` already pins 3.13 for Vercel.

**NLTK data** is committed in `nltk_data/` (English only, about 0.3 MB). To recreate it:
```bash
python scripts/fetch_nltk_data.py
```
If this fails with `CERTIFICATE_VERIFY_FAILED` (common with python.org installers on macOS), prefix it with `SSL_CERT_FILE=$(python -m certifi)` or run `/Applications/Python\ 3.13/Install\ Certificates.command`.

## Secrets in `.env` (never committed)
```bash
cp .env.example .env    # then edit .env in your editor
```
Leave `DATABASE_URL` empty locally: the app then uses a SQLite file in `.data/` (created automatically, gitignored). To try Postgres locally, paste a Neon connection string there (or run `vercel env pull .env.local`).
| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key (server-side only) |
| `APP_PASSWORD` | Password for the app's login screen |
| `DATABASE_URL` | Postgres (Neon) connection string. Leave empty locally to use SQLite in `.data/` (gitignored). `POSTGRES_URL` also works |
| `SQLITE_PATH` | Optional: where the local SQLite file lives (default `.data/devadvisory.sqlite3`) |
| `CRON_SECRET` | Secret the Jonas cron must send as `Authorization: Bearer …`; unset = the cron route always returns 401 |
| `MAX_EXPERTS` | Optional, 1–3 (default 3) |

- `.gitignore` lists `.env`, `.env.*` (except `.env.example`) and `.vercel/`. Check with `git check-ignore .env`.
- Add the same variables in Vercel → Project → Settings → Environment Variables. `vercel env pull .env.local` downloads them for local use (also gitignored).
- Without `ANTHROPIC_API_KEY` the app still runs: analysis and routing work, and each advisor card says the key is not configured.
- Without `APP_PASSWORD` the server refuses every request (it fails closed).

## Run
| Purpose | Command |
|---|---|
| Fast iteration (auto-reload, serves `public/` too) | `uvicorn api.index:app --reload --env-file .env` → http://127.0.0.1:8000 |
| Closest to production (rewrites, static output, env) | `vercel dev` → http://localhost:3000 (first run links the project) |
| Preview deploy | `vercel` (gets a preview URL); production: `vercel --prod` or push to `main` |

## Test
| Check | Command | Cost |
|---|---|---|
| Routing test set (pass rate + precision) | `python scripts/run_routing_tests.py` (`-v` lists every case) | free |
| Unit tests: NLP, router, agents, password gate, storage (SQLite), memory proposals, chat history, notebook, cron auth | `pytest -q` (each test gets its own temporary SQLite file) | free |
| API smoke test | `curl -X POST localhost:8000/api/chat -H "X-App-Password: $APP_PASSWORD" -H "Content-Type: application/json" -d '{"message":"How should I price my iOS app?","mode":"team","history":[]}'` | about $0.002 |
| Wrong password | the same request without the header returns 401 | free |
| Bundle size before deploying | set `VERCEL_ANALYZE_BUILD_OUTPUT=1` on a preview deploy and read the function size in the build log (expect about 200 MB; the limit is 500 MB) | free |

## API
| Route | Body | Returns |
|---|---|---|
| `POST /api/login` | `{password}` | 204, or 401 |
| `GET /api/experts` | – | display names and personas from `.claude/agents/` |
| `POST /api/analyze` | `{message}` | NLTK + spaCy analysis and routing (no Claude call) |
| `POST /api/chat` | `{message, mode: "auto" \| "team" \| "orchestrator" \| <advisor id>, history: [last 6 {role, content, speaker}], conversation_id?}` | analysis, routing, `answers[]` (each with `content`; the trend scout's adds `sources[]`; Amara's adds `proposals[]`), `merged` (team mode), `conversation_id`, `saved` |
| `GET /api/resources` | – | sections and links from `docs/resources.md` |
| `GET /api/conversations` | – | saved chats, newest first |
| `GET /api/conversations/{id}` | – | one chat: messages (with mode, timestamps) and their proposals |
| `DELETE /api/conversations/{id}` | – | 204 |
| `GET /api/project` | – | project file, stage names, pending proposals |
| `PUT /api/project` | any of `{app_idea, stage, next_milestone, deadlines[], key_decisions[]}` | saved project |
| `POST /api/proposals/{id}/approve` | optional `{value}` (the edited value) | updated project; 409 if the field changed since |
| `POST /api/proposals/{id}/dismiss` | – | the dismissed proposal |
| `GET /api/notebook` | – | Jonas's entries, newest first |
| `POST /api/notebook/run` | – | new entry (Run Now; about a minute, up to 3 web searches) |
| `GET /api/cron/jonas` | header `Authorization: Bearer <CRON_SECRET>` | new entry (scheduled run), or `{skipped}` |

All routes except `/api/login` and the cron route need the `X-App-Password` header (`APP_PASSWORD`; owner only). The browser still sends the last 6 messages with each request, so advisors see the same context as before. When a database is available, each chat is also saved (messages, mode, timestamps) so it can be reopened and continued on any device; without one the chat lives only in the tab (`sessionStorage`).

Sources: [Vercel CLI `dev`](https://vercel.com/docs/cli/dev), [`vercel env`](https://vercel.com/docs/cli/env), [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi), [Python version on Vercel](https://vercel.com/docs/functions/runtimes/python/python-version), [NLTK data install](https://www.nltk.org/data.html), [Uvicorn settings](https://uvicorn.dev/settings/).
