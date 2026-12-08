---
name: routing-map
description: Maps NLP signals (entity ids, keywords) to the eight stage-advisor ids, enforces the 3-expert cap, sends planning and unmatched questions to the Chief of Staff, routes memes and trending questions to the trend scout, and defines how the routing test set is scored. Use when choosing experts for a question, changing EntityRuler patterns, or evaluating the router.
---

# Routing map

**Source of truth:** [advisor/routing_rules.json](../../../advisor/routing_rules.json), applied by `advisor/router.py`. Entity patterns live in `advisor/patterns.jsonl`. This page summarizes them; if they disagree, the JSON wins. Update both together.

Routable stage advisors (stage order): `idea-validation` (1), `product-designer` (2), `build-lead` (3), `release-compliance` (4), `growth-advisor` (5), `revenue-advisor` (6), `retention-support` (7), `business-ops` (8).
Also routable: `trend-scout` (Jonas, web search) by its own rule. Not scored: `orchestrator` (Chief of Staff; fallback and team-mode merger).

| Signal | Routes to (weight) |
|---|---|
| Entity ids `ios`, `android` | build-lead (1) |
| Entity ids `swift`, `kotlin`, `dart`, `flutter`, `react_native`, `jetpack_compose`, `widgetkit`, `firebase`, `supabase`, `ai_builder` | build-lead (2) |
| Entity ids `app_store`, `google_play` | growth-advisor (1), release-compliance (1) |
| Entity ids `testflight` | build-lead (1), release-compliance (2) |
| Entity ids `ad_network`, `payments`, `analytics` | revenue-advisor (2) |
| Entity ids `att` | release-compliance (1), revenue-advisor (2) |
| Entity ids `social` | growth-advisor (2) |
| Entity ids `figma` | product-designer (2) |
| Entity ids `llc`, `ein`, `irs`, `duns`, `tax_form`, `vat`, `sole_prop` | business-ops (2) |
| spaCy label MONEY | revenue-advisor (1) |
| Trend keywords: meme, memes, trending (`trend_scout` in the JSON) | trend-scout (3, once per message) |
| Keywords: idea, ideas, validate, validation, validated, worth, market, competitor, competitors, competition, research, demand, interview, interviews, survey, niche, target, customer, … | idea-validation (1 each) |
| Keywords: design, designs, redesign, designer, ui, ux, screen, screens, flow, flows, onboarding, onboard, navigation, wireframe, wireframes, mockup, mockups, prototype, … | product-designer (1 each) |
| Keywords: code, coding, coder, build, building, developer, stack, backend, auth, authentication, login, database, server, api, prompt, prompts, ai, library, … | build-lead (1 each) |
| Keywords: crash, crashes, crashing, bug, bugs, test, testing, tester, testers, beta, release, reject, rejected, rejection, guideline, guidelines, privacy, policy, … | release-compliance (1 each) |
| Keywords: launch, launching, marketing, market, aso, keyword, keywords, screenshot, screenshots, rank, ranking, listing, subtitle, description, audience, download, downloads, install, … | growth-advisor (1 each) |
| Keywords: price, pricing, charge, subscription, subscriptions, trial, paywall, ad, ads, banner, interstitial, rewarded, mediation, ecpm, cpm, fill, revenue, monetize, … | revenue-advisor (1 each) |
| Keywords: retention, retain, churn, return, returning, engagement, engage, uninstall, uninstalls, leave, leaving, active, rating, ratings, star, stars, reply, respond, … | retention-support (1 each) |
| Keywords: llc, company, business, incorporate, tax, taxes, irs, accountant, lawyer, attorney, contract, contracts, freelancer, freelancers, contractor, contractors, nda, agreement, … | business-ops (1 each) |

Keyword lists are abbreviated here; the JSON has the full lists. Keywords are matched against the message's lowercased content words and spaCy lemmas (so "rejected" also matches "reject").

Notes on tricky signals:
- `ios`/`android` weigh only 1 for build-lead, so "how much ad revenue on iOS" stays with revenue-advisor.
- "ads" and ad formats (banner, interstitial, rewarded, eCPM, fill, mediation) belong to revenue-advisor, not growth-advisor; paid promotion words ("campaign", "influencer") belong to growth-advisor.
- `att` (App Tracking Transparency, IDFA, SKAdNetwork) goes to revenue-advisor (2) with release-compliance (1) for the privacy side.
- "viral" stays a growth-advisor keyword; it does not route to Jonas. "trends" alone (lemma `trend`) doesn't either, only "trending".
- "review" is deliberately not a keyword: store review (release-compliance) and user reviews (retention-support) are told apart by "reject/guideline" vs "rating/star/reply".

Rules:
1. Add up the weights per advisor. Keep advisors with score ≥ 2 (`min_score`), plus the top scorer, **at most 3** (`max_experts`, or `MAX_EXPERTS` if lower).
2. Single-advisor mode: the user picked the advisor (any stage advisor, the trend scout, or the Chief of Staff); skip routing.
3. **Planning/ops questions** (`planning.phrases`: "where do I start", "what first", "what's next", "next steps", "am I on track", "milestone", "deadline"…) go to `orchestrator` alone, unless one advisor scores ≥ 4 (`planning.override_score`), which means the question is clearly about that stage ("where do I start with TikTok marketing?", "rejected under 4.3, next steps?").
4. Nothing scores: route to `orchestrator` (`fallback`), who answers alone with next steps, the current stage, next milestone and a suggested date.
0. **Before any of this** (`advisor/addressing.py`, Auto and Whole team modes): a message that *starts* by addressing advisors by first name ("Amara, ...", "Amara: ...", "@Amara ...", "Hey Amara, ...", "Amara and Ingrid, ..."; names read from the agent files' `display_name`) goes to those advisors (at most 3) and keyword routing is skipped; the reason reads "addressed by name". A name later in the message ("why did Diego take it?") does nothing. A message that is basically just a rerun command ("rerun", "rerun that", "rerun on Auto", "run that again", "redo that") re-sends the previous user message through Auto routing (or to the advisors it addresses: "Amara, rerun that"); the command's own words are never routed.
0a. **Numbered replies are always paired in code:** when the message starts "1)", "1.", "1:" or "a)" and the latest advisor reply has a numbered list of at least 2 items, each number is paired with that item (text and title) before any advisor sees it, in every mode. Who answers: a name at the start wins; else an owner list routes per item (below); else the advisor who wrote the list; else normal routing. A number in no item → the advisor asks one short question; a number that fits more than one list in that reply → the app asks which, with no AI call.
0b. **Numbered replies** (`advisor/numbered.py`, Auto and Whole team modes, after name addressing and rerun): a message that starts "1)", "1.", "1:" or "a)" and answers a numbered owner list in the latest advisor reply (items start with an advisor's first name or Skope; "You" is read for old chats) is split by number: item N goes to the owner of item N, Skope's items go to `orchestrator`, owners keep the cap of 3 (extra items are reported in one line, not dropped silently), and a number with no item or no readable owner is routed by keywords on that item's text. No merge.
5. The trend scout is routed only on its trend keywords (weight 3, so one hit is enough, and it counts toward the cap of 3); the orchestrator is routed only alone (planning questions and the fallback), and merges in team mode.

## Scoring the router
Test set: [docs/routing-test-set.json](../../../docs/routing-test-set.json). Run `python scripts/run_routing_tests.py` (add `-v` for every case).
- **Pass**: every `must` id is in the routed set (max 3).
- **Precision**: share of routed ids that are in `must ∪ may`.
- **Coverage**: every stage advisor is a `must` in at least two questions (checked by `tests/test_core.py`).
Report pass rate and precision after any change to the rules, the patterns, or the test set. Current: 50/50 pass (original 45/45), 98% precision.
