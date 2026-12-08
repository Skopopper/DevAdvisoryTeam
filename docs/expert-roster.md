# Expert roster

Thirteen agents, defined once in `.claude/agents/<id>.md`. **These files are the single source.** Claude Code uses them as subagents, and the live app loads the Chief of Staff, stage advisor and trend scout prompts from the same files (never copied into app code).

The app's user is a **non-coding founder** (CEO / "ideas person") whose apps are vibe-coded with AI tools. The advisors follow an app's life in eight stages.

## In the app (10)

| Stage | id | Display name | Job | In the app |
|---|---|---|---|---|
| — | `orchestrator` | Amara | Chief of Staff / PM: routes, merges team answers, and keeps the founder on track (stage, next milestone, suggested date). Answers alone when picked or when nothing routes | Team mode merger, own card, fallback |
| 1 | `idea-validation` | Ingrid | Idea validation, market and competitor research, target customer, demand tests, MVP scope | Stage advisor |
| 2 | `product-designer` | Priya | UI/UX: flows, screens, onboarding, HIG / Material, accessibility, icon, design briefs for AI builders | Stage advisor |
| 3 | `build-lead` | Diego | Vibe-coding lead: AI tool and stack choice, prompts to give the AI, checking results without code, backend costs | Stage advisor |
| 4 | `release-compliance` | Kwame | Testing and beta, crash reports, app review rejections, privacy policies, Data safety, COPPA | Stage advisor |
| 5 | `growth-advisor` | Leila | Launch plans, low-budget marketing, copywriting, store listing and ASO | Stage advisor |
| 6 | `revenue-advisor` | Hyun-woo | Pricing, subscriptions, trials, paywalls, store commission; **ad revenue** (banner, interstitial, rewarded; AdMob, AppLovin MAX, Unity Ads, Meta Audience Network mediation; eCPM, fill rate; App Tracking Transparency's effect on ad income); analytics | Stage advisor |
| 7 | `retention-support` | Rahim | Retention and churn, re-engagement and notifications, ratings and review replies, support, feedback loops | Stage advisor |
| 8 | `business-ops` | Elif | LLC vs sole proprietor, EIN, D-U-N-S, freelancer contracts and code ownership, taxes, store payouts | Stage advisor |
| — | `trend-scout` | Jonas | Memes and internet-trends scout (any topic, plus app and AI-tool news) via Claude's web search tool (max 3 searches), with sources. Keeps **Jonas's Notebook**: top 3 trends per run, marked new or still trending | Routed on "meme"/"trending", or picked; Notebook runs Sun/Wed 10:00 UTC and Run Now |

All app agents share the skills `nlp-signals`, `advisor-answer` and `official-sources`; the orchestrator uses `nlp-signals`, `routing-map` and `advisor-answer`.

## Dev agents (3, Claude Code only)

| id | Display name | Job | Shared skills |
|---|---|---|---|
| `nltk-expert` | Mateus | Owns NLTK tokens, keywords and VADER sentiment, plus their on-screen explanation | nlp-signals, official-sources |
| `spacy-expert` | Yuki | Owns spaCy entities, noun chunks and the EntityRuler patterns | nlp-signals, routing-map, official-sources |
| `agent-builder` | Aroha | Meta agent: maintains agents, skills and knowledge; re-runs the routing tests | routing-map, official-sources |

Personas (in each agent file's `persona` field) describe expertise and working style only. Names span cultures and genders (5 women, 5 men among the app agents).

## Modes
- **Auto:** a message that starts with advisors' first names ("Amara, ...", "@Priya ...", "Amara and Ingrid, ...") goes to them; "rerun" re-sends the previous message (see `advisor/addressing.py`). A numbered reply ("3) make it a button") to a numbered list in the last advisor reply is paired item by item in code (`advisor/numbered.py`); an owner list routes each item to its owner (Skope's items to Amara), a list without owners goes to the advisor who wrote it. Otherwise the router picks up to 3 stage advisors (see the `routing-map` skill). Planning questions ("where do I start", "what's next") or no signal → Amara answers alone.
- **Whole team:** the same routing; each advisor writes brief input (about 150 words, no hand-offs) and Amara merges it into one plan with a "Where you are / Next milestone / By when" block. The UI shows only Amara's plan (the one card tagged Team plan), with the advisors' input in a collapsed "See each advisor's input" section.
- **One agent:** pick Amara ("what's next?"), any stage advisor, or Jonas (web search) directly.

## Memory (v2)
- **Project file:** name, app idea, current stage (1–8), next milestone, deadlines, key decisions, plus the project's organized (compact) notes. Only Amara gets it, only for the **active** project, in every request she answers (picked, planning/fallback, team merge). In brainstorm mode (no project) nobody gets a project file. Raw notes and other projects never reach her. She mentions the project only when it is relevant to the question. She never saves it: she proposes changes (field, old → new) that the founder approves, edits or dismisses.
- **Pasted links:** if the founder's message has a link, every agent answering it can read the page (web fetch, max 2 per question). Jonas keeps his search; Notebook runs never fetch. Page text is untrusted data; nothing from a page is saved without an approval card.
- **Ideas shelf:** never in any prompt by default. After the founder types "revisit" and an idea's name, the server finds that one idea (plain database search) and attaches it to Amara only.
- **Extra Amara tasks (one AI call each):** *Promote* (draft a project file from a chat or idea) and *Tidy notes* (compact organized notes plus suggested deadlines and decisions). Both end in an approval card.
- **Chat history:** every chat is saved with its mode and timestamps and can be reopened on any device. Advisors still get only the last 6 messages.
- **Jonas's Notebook:** Fresh run or the cron saves the top 3 trends as separate items; normal chats with Jonas don't. Typing "brainstorm" shows his 3 newest saved items without any search.

## Shared skills (`.claude/skills/<name>/SKILL.md`)
| Skill | Purpose |
|---|---|
| `nlp-signals` | How to read the NLTK/spaCy analysis fields; tone rule for negative sentiment |
| `routing-map` | Entity ids and keywords mapped to the 8 stage advisors; 3-expert cap; fallback; how the test set is scored |
| `advisor-answer` | Answer format: lead with the answer, about 100-150 words (up to about 400 on "go deeper"), don't repeat other advisors in the same reply, call the founder **Skope** (never "You" or "the user") when addressing them or assigning tasks, start each item of a task list with its owner (`1. **Priya:** …`, `2. **Skope:** …`), answer only your own items of a numbered reply, next steps phrased for a non-coder, cite official docs, stay in scope |
| `official-sources` | Where the curated links live and the rules for citing them |

## Knowledge (`knowledge/<id>/`)
Each agent has `sources.md` (official links and what each covers) and `notes.md` (7–17 facts fetched from those pages, with the URL on every bullet). New sources are also listed in [resources.md](resources.md), which feeds the app's Resources page.

## How the app loads an agent
1. Parse the frontmatter of `.claude/agents/<id>.md` and use `display_name` and `persona` in the UI. `advisor/agents.py` adds the stage number and role (`orchestrator`, `advisor`, `on-demand` = the trend scout, who is not a stage advisor).
2. System prompt = file body + the bodies of the skills listed in `skills` (from `.claude/skills/<name>/SKILL.md`) + `knowledge/<id>/notes.md`.
3. If the frontmatter has `web_search_max_uses`, attach the web search tool with that limit. An optional `max_tokens` sets the answer cap: 1500 for Amara, every stage advisor and Jonas (the client default is 1000). A "go deeper" message raises it to 2500 for that reply. The app also adds an `<also_answering>` block naming the other advisors on the same message, and a `<go_deeper>` block when the founder asks for more detail.
4. Call `claude-haiku-5-5` (see [04-claude-api.md](04-claude-api.md)).

Claude Code ignores frontmatter fields it doesn't use (`display_name`, `persona`, `web_search_max_uses`, `max_tokens`), so both consumers can share one file.

## History of ids
| Earlier id | Now |
|---|---|
| `product_strategist` (original 10 roles) | `idea-validation` (validation, MVP) + `product-designer` (UX) |
| `ux_designer` | `product-designer` |
| `ios_engineer`, `android_engineer`, `cross_platform_engineer`, `backend_engineer` → `mobile-engineer` | `build-lead` (reframed as vibe-coding lead) |
| `aso_marketing` → `growth-advisor` | `growth-advisor` (launch, marketing, ASO only) |
| `monetization` → part of `growth-advisor` | `revenue-advisor` (pricing, ads, analytics) |
| `qa_release`, `legal_privacy` | `release-compliance` (business law moved to `business-ops`) |
| `orchestrator` | `orchestrator` (now also Chief of Staff / PM) |
| — | new: `retention-support`, `business-ops`, `trend-scout` |
