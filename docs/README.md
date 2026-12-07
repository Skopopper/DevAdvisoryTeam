# SkoDevTeam: research docs

Background research for the NLP final project: a web app where a non-coding founder, who builds apps with AI coding tools, chats with one AI advisor or the whole advisory team. NLTK and spaCy analyze each message, and the results are shown on screen and used to route the question.

| # | File | Topic |
|---|---|---|
| 1 | [01-nltk.md](01-nltk.md) | What NLTK does best: tokenizing, stopwords, VADER sentiment, keywords |
| 2 | [02-spacy.md](02-spacy.md) | What spaCy does best: entities, noun chunks, EntityRuler for app-dev terms |
| 3 | [03-vercel-deployment.md](03-vercel-deployment.md) | Vercel Hobby: Python functions, size limits, measured bundle size, architecture |
| 4 | [04-claude-api.md](04-claude-api.md) | Claude API (`claude-haiku-5-5`): server-side key, password gate, cost controls |
| 5 | [05-expert-roles.md](05-expert-roles.md) | Expert roles a solo mobile developer needs |
| 6 | [06-case-studies.md](06-case-studies.md) | Four solo-developer case studies with sources |
| 7 | [07-local-dev.md](07-local-dev.md) | Run and test locally on a Mac, `.env` handling |
| 8 | [08-routing-test-set.md](08-routing-test-set.md) | 20 labeled questions for checking routing ([JSON](routing-test-set.json)) |
| – | [expert-roster.md](expert-roster.md) | The 8 agents, their display names and skills, and how the app loads them |
| – | [resources.md](resources.md) | Every official link used (source for the app's Resources page) |

**Key decisions so far**
- One FastAPI app on Vercel. spaCy + `en_core_web_sm` + NLTK fit easily: about 210 MB measured, against a 500 MB Python limit.
- The NLTK data is bundled in the repo, not downloaded at runtime. The spaCy model is installed from its wheel URL in `requirements.txt`.
- `claude-haiku-5-5` with `max_tokens` 1500 per advisor (2500 on "go deeper"), answers of about 100-150 words, effort `low`, and at most 3 experts per question: about $0.002 per team answer.
- The API key and the app password live only in environment variables, and `.env` is gitignored.
- The 10 researched roles became 8 stage advisors (idea → design → build → test & release → launch → revenue → after launch → business), a memes and trends scout with web search (routed on "meme"/"trending" since v2), a Chief of Staff (orchestrator), 2 NLP owners and 1 meta agent; see [expert-roster.md](expert-roster.md). Agents live in `.claude/agents/`, skills in `.claude/skills/`, and per-agent facts in `knowledge/<id>/`.
