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
| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key (server-side only) |
| `APP_PASSWORD` | Password for the app's login screen |
| `GUEST_KEY` | Optional second secret for `?key=` links (see [03-vercel-deployment.md](03-vercel-deployment.md)); unset = off |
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
| Unit tests: NLP keys, PROG_LANG entities, router, agent loading, password gate, no-key error | `pytest -q` | free |
| API smoke test | `curl -X POST localhost:8000/api/chat -H "X-App-Password: $APP_PASSWORD" -H "Content-Type: application/json" -d '{"message":"How should I price my iOS app?","mode":"team","history":[]}'` | about $0.002 |
| Wrong password | the same request without the header returns 401 | free |
| Bundle size before deploying | set `VERCEL_ANALYZE_BUILD_OUTPUT=1` on a preview deploy and read the function size in the build log (expect about 200 MB; the limit is 500 MB) | free |

## API
| Route | Body | Returns |
|---|---|---|
| `POST /api/login` | `{password}` | 204, or 401 |
| `GET /api/experts` | – | display names and personas from `.claude/agents/` |
| `POST /api/analyze` | `{message}` | NLTK + spaCy analysis and routing (no Claude call) |
| `POST /api/chat` | `{message, mode: "auto" \| "team" \| "orchestrator" \| <advisor id>, history: [last 6 {role, content, speaker}]}` | analysis, routing, `answers[]` (the trend scout's answer adds `sources[]`), `merged` (team mode) |
| `GET /api/resources` | – | sections and links from `docs/resources.md` |

All routes except `/api/login` need the `X-App-Password` header. The server keeps no state: the browser stores the chat for the tab (`sessionStorage`) and sends the last 6 messages with each request.

Sources: [Vercel CLI `dev`](https://vercel.com/docs/cli/dev), [`vercel env`](https://vercel.com/docs/cli/env), [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi), [Python version on Vercel](https://vercel.com/docs/functions/runtimes/python/python-version), [NLTK data install](https://www.nltk.org/data.html), [Uvicorn settings](https://uvicorn.dev/settings/).
