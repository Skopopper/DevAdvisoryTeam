# 3. Deploying on Vercel (Hobby, free)

## How Python functions work
- Vercel runs **ASGI/WSGI apps** (FastAPI, Flask) as Vercel Functions. It finds an entrypoint (`app.py`, `index.py`, `main.py`, … or the same files in `src/` or `app/`) that defines a top-level `app`. Every request is routed to that app. The older style of one file per route in `/api` still works.
- Dependencies come from `requirements.txt` or `pyproject.toml`. Python **3.12 is the default**. 3.13 and 3.14 are also available (set it in `.python-version` or `pyproject.toml`).
- The filesystem is read-only at runtime except `/tmp`. Paths are relative to the **project root**. Nothing is tree-shaken: every reachable file is bundled.
- Streaming responses are supported. Fluid compute is on by default for new projects. While a function waits on the Claude API, that I/O does not count as active CPU.

## Hobby limits (Fluid compute)
| Limit | Hobby |
|---|---|
| Bundle size (uncompressed) | **500 MB for Python** (250 MB other runtimes). Large Functions beta allows up to 5 GB |
| Memory | 2 GB / 1 vCPU |
| Max duration | 300 s |
| Request / response body | 4.5 MB |

## Do spaCy + en_core_web_sm + NLTK data fit? **Yes, comfortably.**
Measured in a clean Python 3.13 venv on macOS (Linux wheels are similar):

| Item | Size |
|---|---|
| All of site-packages (spacy, en_core_web_sm, nltk, anthropic, fastapi, numpy, pydantic, plus pip/setuptools) | **210 MB** |
| of which: spacy 28 MB · numpy 34 MB · anthropic 36 MB · en_core_web_sm 15 MB · nltk 13 MB | |
| NLTK data (`punkt_tab`, `stopwords`, `vader_lexicon`) | 15 MB (≈ 7 MB without the `.zip` copies) |

That is well under 500 MB. Memory is fine too: the small model needs a few hundred MB, and Hobby gives 2 GB.

### What to do so it actually works on Vercel
1. **Install the spaCy model from `requirements.txt`.** `python -m spacy download` is not run at build time, so pin the wheel URL instead:
   ```
   fastapi
   anthropic
   nltk==3.10.4
   spacy==3.8.*
   en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
   ```
2. **Commit a trimmed `nltk_data/` folder** (only the three packages, without `.zip` files). At startup, call `nltk.data.path.insert(0, "nltk_data")`. Never call `nltk.download()` at runtime: it is slow and only `/tmp` is writable.
3. **Load models once at module level** (`nlp = spacy.load(...)` outside the handler). Warm invocations then reuse them. Expect a cold start of roughly 1–3 s.
4. Use `excludeFiles` in `vercel.json` to keep tests and docs out of the bundle. To see sizes, set `VERCEL_ANALYZE_BUILD_OUTPUT=1`, which prints function sizes in the build log.

## Recommended architecture
```
Browser (static HTML/JS in /public)
   │  POST /api/chat  {message, expert|"team", password}
   ▼
FastAPI app on Vercel (one Python function)
   ├─ password check (env APP_PASSWORD; owner only)
   ├─ NLP: NLTK (tokens, stopwords, VADER, keywords) + spaCy (ents, noun chunks, EntityRuler)
   ├─ router: entities + keywords → 1–3 experts
   ├─ Claude API (claude-haiku-5-5), key in env ANTHROPIC_API_KEY
   └─ storage: Neon Postgres (DATABASE_URL) for project memory, chat history, Jonas's Notebook
   ▼
JSON {nlp: {...}, routing: [...], answers: [...]}
```

## Owner-only access
Only `APP_PASSWORD` logs in. The secret-link guest key from v1 (`GUEST_KEY`, `?key=` links) was removed in v2: the variable is ignored, and old links just show the password screen. You can delete `GUEST_KEY` from Vercel.

## Database: Neon Postgres (v2)
Projects, ideas, notes, chat history and Jonas's Notebook need a database. `advisor/storage.py` uses Postgres when `DATABASE_URL` (or `POSTGRES_URL`) is set and creates its tables on first use. Locally, with neither set, it uses a SQLite file in `.data/` (gitignored). On Vercel the filesystem is read-only, so without a database URL the app still chats but the Project, Notebook and History features answer "No database is connected". The first request after deploying runs the phase A schema step on Neon: it only creates new tables and adds new nullable columns, in one transaction (rolled back if it fails), and moves or deletes nothing. If it fails, the server log shows "the projects/ideas schema step FAILED" and the app keeps working on the old tables. Existing data (the old single project, old notebook entries) is not migrated; you start with no projects.

1. Vercel → Project → **Storage** (or Marketplace) → **Neon** → create a database and connect it to this project. This adds `DATABASE_URL` (and `POSTGRES_URL`) to the project's environment variables.
2. Pick the environments: **Production** at least. If you also tick **Preview**, previews write to the same data unless you give Preview its own Neon branch.
3. Redeploy so the function sees the new variables. Tables are created automatically.

The Python driver is `psycopg[binary]` (in `requirements.txt`). The app opens one short connection per operation, which works with Neon's pooled connection string.

## Scheduled Jonas (Vercel cron, v2)
`vercel.json` adds:
```json
"crons": [{ "path": "/api/cron/jonas", "schedule": "0 10 * * 0,3" }]
```
- **Schedule:** Sundays and Wednesdays at **10:00 UTC**. Cron times are always UTC: that is 5 am EST in winter, 6 am EDT in summer.
- **Hobby precision:** a Hobby cron fires **anytime within the hour** (10:00–10:59), and Hobby allows at most one run per day per job (this schedule complies).
- **Production only:** Vercel invokes crons on the production deployment only, never on previews. Pushing the `v2-memory-jonas` branch creates a preview, so the cron starts only after this work reaches `main`.
- **Auth:** set `CRON_SECRET` (a random string, 16+ characters) in the project's environment variables. Vercel sends it as `Authorization: Bearer <CRON_SECRET>`; the endpoint refuses any other request with 401, and refuses everything if `CRON_SECRET` is unset. A deployment captures `CRON_SECRET` when it builds, so **redeploy after setting or changing it**.
- **Duration:** `functions."api/index.py".maxDuration` is 300 s (the Hobby maximum), enough for a Jonas run with up to 3 web searches. The app is one function, so this limit applies to every route.
- **Duplicates:** if a scheduled entry was saved in the last 6 hours, a repeated delivery is skipped.
- Vercel now calls Cron Jobs a legacy feature to be migrated to Schedules; existing `crons` entries keep working.

**If it ever doesn't fit** (for example, a later switch to `en_core_web_md`/`lg` or extra libraries), in order of preference:
1. Enable **Large Functions** (beta, up to 5 GB). New projects are eligible by default; existing ones set `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`.
2. Replace the statistical model with `spacy.blank("en")` + EntityRuler (only a few MB). You lose built-in NER and noun chunks.
3. Split it up: keep the frontend and Claude call on Vercel, and run the NLP service separately (a container on Render, Fly.io, or a Hugging Face Space).

Sources: [Cron jobs: manage](https://vercel.com/docs/schedules/cron-jobs/manage-cron-jobs), [Cron jobs: usage and pricing](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing), [Python runtime](https://vercel.com/docs/functions/runtimes/python), [Functions limits](https://vercel.com/docs/functions/limitations), [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi), [vercel.json functions config](https://vercel.com/docs/project-configuration/vercel-json#functions), [Fluid compute](https://vercel.com/docs/fluid-compute), [spaCy model install via URL](https://spacy.io/usage/models#download-pip).
