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
   ├─ password check (env APP_PASSWORD, or the optional GUEST_KEY)
   ├─ NLP: NLTK (tokens, stopwords, VADER, keywords) + spaCy (ents, noun chunks, EntityRuler)
   ├─ router: entities + keywords → 1–3 experts
   └─ Claude API (claude-haiku-5-5), key in env ANTHROPIC_API_KEY
   ▼
JSON {nlp: {...}, routing: [...], answers: [...]}
```

## Secret-link guest access (`GUEST_KEY`)
To let someone (for example a grader) open the app without typing the password, add an optional environment variable in Vercel → Project → Settings → Environment Variables:

| Variable | Purpose |
|---|---|
| `GUEST_KEY` | A second secret that works like the password. Optional: if unset or empty, only `APP_PASSWORD` works. |

Then share a link in the form `https://<your-app>.vercel.app/?key=<GUEST_KEY value>`. It works on every page (Chat and Resources). The page checks the key with `/api/login`, keeps it for that browser tab only (like a typed password), and removes `?key=` from the address bar. A wrong key just shows the normal password screen.

- Choose a long random value, and keep it out of the repo, chat logs and screenshots; anyone with the link can use the app and spend your Claude credits.
- To revoke access, change or delete `GUEST_KEY` in Vercel and redeploy.

**If it ever doesn't fit** (for example, a later switch to `en_core_web_md`/`lg` or extra libraries), in order of preference:
1. Enable **Large Functions** (beta, up to 5 GB). New projects are eligible by default; existing ones set `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`.
2. Replace the statistical model with `spacy.blank("en")` + EntityRuler (only a few MB). You lose built-in NER and noun chunks.
3. Split it up: keep the frontend and Claude call on Vercel, and run the NLP service separately (a container on Render, Fly.io, or a Hugging Face Space).

Sources: [Python runtime](https://vercel.com/docs/functions/runtimes/python), [Functions limits](https://vercel.com/docs/functions/limitations), [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi), [vercel.json functions config](https://vercel.com/docs/project-configuration/vercel-json#functions), [Fluid compute](https://vercel.com/docs/fluid-compute), [spaCy model install via URL](https://spacy.io/usage/models#download-pip).
