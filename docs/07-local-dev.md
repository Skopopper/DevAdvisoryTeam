# 7. Running and testing locally on a Mac

## One-time setup
```bash
brew install python@3.13 node          # Vercel supports 3.12 (default), 3.13, 3.14
npm i -g vercel                         # Vercel CLI
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt         # includes the en_core_web_sm wheel URL
echo "3.13" > .python-version           # same Python version on Vercel
```

**NLTK data (one time; then commit `nltk_data/`):**
```bash
python -c "import nltk; [nltk.download(p, download_dir='nltk_data') for p in ['punkt_tab','stopwords','vader_lexicon']]"
```
If this fails with `CERTIFICATE_VERIFY_FAILED` (common with python.org installers on macOS), run `/Applications/Python\ 3.13/Install\ Certificates.command`, or prefix the command with `SSL_CERT_FILE=$(python -m certifi)`. Then delete the `.zip` copies inside `nltk_data/`.

## Secrets in `.env` (never committed)
```
ANTHROPIC_API_KEY=sk-ant-...
APP_PASSWORD=choose-something
MAX_EXPERTS=3
```
- `.gitignore` already lists `.env`, `.env.*`, and `.vercel/`. Check with `git check-ignore .env`.
- Add the same variables in the Vercel dashboard for Production/Preview. `vercel env pull .env.local` downloads them for local use (that file is gitignored too).
- With `vercel dev`, local env files are loaded automatically. With plain uvicorn, use `python-dotenv` (`load_dotenv()`) or `uvicorn --env-file .env`.

## Run
| Purpose | Command |
|---|---|
| Fast iteration (auto-reload) | `uvicorn app:app --reload --env-file .env` → http://127.0.0.1:8000 |
| Closest to production (routing, static files, env) | `vercel dev` → http://localhost:3000 (first run links the project) |
| Preview deploy | `vercel` (gets a preview URL); production: `vercel --prod` or push to `main` |

## Test
- **Unit tests (no API cost):** `pytest` on `nltk_analyze`, the spaCy entity extraction, and the router, using [08-routing-test-set.md](08-routing-test-set.md) / `routing-test-set.json`. Score it as: every `must` expert is in the routed set.
- **API smoke test:** `curl -X POST localhost:8000/api/chat -H "X-App-Password: $APP_PASSWORD" -H "Content-Type: application/json" -d '{"message":"How should I price my iOS app?","mode":"team"}'`
- **Wrong password:** the same request without the header should return 401.
- **Size check before deploying:** set `VERCEL_ANALYZE_BUILD_OUTPUT=1` on a preview deploy and read the function size in the build log (expect around 200 MB, limit 500 MB).

Sources: [Vercel CLI `dev`](https://vercel.com/docs/cli/dev), [`vercel env`](https://vercel.com/docs/cli/env), [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi), [Python version on Vercel](https://vercel.com/docs/functions/runtimes/python/python-version), [NLTK data install](https://www.nltk.org/data.html), [Uvicorn settings](https://uvicorn.dev/settings/).
