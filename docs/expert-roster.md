# Expert roster

Eight agents, defined once in `.claude/agents/<id>.md`. **These files are the single source.** Claude Code uses them as subagents, and the live app loads the orchestrator and advisor prompts from the same files (never copied into app code).

| id | Display name | Job | Shared skills | In the app |
|---|---|---|---|---|
| `orchestrator` | Amara Okafor | Picks up to 3 advisors from the NLP analysis and merges their answers into one plan | nlp-signals, routing-map, advisor-answer | Team mode |
| `nltk-expert` | Mateus Oliveira | Owns NLTK tokens, keywords and VADER sentiment, plus their on-screen explanation | nlp-signals, official-sources | Analysis panel (dev agent) |
| `spacy-expert` | Yuki Tanaka | Owns spaCy entities, noun chunks and the EntityRuler app-dev patterns | nlp-signals, routing-map, official-sources | Analysis panel (dev agent) |
| `agent-builder` | Aroha Ngata | Meta agent: maintains agents, skills and knowledge; re-runs the routing tests | routing-map, official-sources | No (dev only) |
| `product-designer` | Priya Raman | Idea validation, MVP scope, roadmap, onboarding, UX, accessibility | nlp-signals, advisor-answer, official-sources | Advisor |
| `mobile-engineer` | Diego Hernández | iOS, Android, Flutter, React Native, Firebase and backend costs | nlp-signals, advisor-answer, official-sources | Advisor |
| `growth-advisor` | Leila Haddad | ASO, launch plans, pricing, trials, paywalls, ads | nlp-signals, advisor-answer, official-sources | Advisor |
| `release-compliance` | Kwame Mensah | Testing, betas, app review, privacy policies, Data safety, COPPA | nlp-signals, advisor-answer, official-sources | Advisor |

Personas (in each agent file's `persona` field) describe expertise and working style only.

## Shared skills (`.claude/skills/<name>/SKILL.md`)
| Skill | Purpose |
|---|---|
| `nlp-signals` | How to read the NLTK/spaCy analysis fields; tone rule for negative sentiment |
| `routing-map` | Entity ids and keywords mapped to advisors; 3-expert cap; how the test set is scored |
| `advisor-answer` | Answer format: 150 words or less, next steps, cite official docs, stay in scope |
| `official-sources` | Where the curated links live and the rules for citing them |

## Knowledge (`knowledge/<id>/`)
Each agent has `sources.md` (official links and what each covers) and `notes.md` (10–15 facts fetched from those pages, with the URL on every bullet).

## How the app loads an agent
1. Parse the frontmatter of `.claude/agents/<id>.md` and use `display_name` and `persona` in the UI.
2. System prompt = file body + the bodies of the skills listed in `skills` (from `.claude/skills/<name>/SKILL.md`) + `knowledge/<id>/notes.md`.
3. Call `claude-haiku-5-5` (see [04-claude-api.md](04-claude-api.md)).

Claude Code ignores frontmatter fields it doesn't use (`display_name`, `persona`), so both consumers can share one file.

## Mapping from the original 10 roles ([05-expert-roles.md](05-expert-roles.md))
| Old id | New id |
|---|---|
| `product_strategist`, `ux_designer` | `product-designer` |
| `ios_engineer`, `android_engineer`, `cross_platform_engineer`, `backend_engineer` | `mobile-engineer` |
| `aso_marketing`, `monetization` | `growth-advisor` |
| `qa_release`, `legal_privacy` | `release-compliance` |
| `orchestrator` | `orchestrator` |
