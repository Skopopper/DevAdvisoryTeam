---
name: routing-map
description: Maps NLP signals (entity ids, keywords) to the four advisor ids, enforces the 3-expert cap, and defines how the routing test set is scored. Use when choosing experts for a question, changing EntityRuler patterns, or evaluating the router.
---

# Routing map

Advisor ids: `product-designer`, `mobile-engineer`, `growth-advisor`, `release-compliance`.

| Signal | Routes to |
|---|---|
| Entity ids `ios`, `android`, `swift`, `kotlin`, `flutter`, `react_native`, `firebase` | mobile-engineer |
| Entity id `app_store`, `google_play` + words like keywords, screenshots, rank, launch | growth-advisor |
| Entity id `app_store`, `google_play` + words like review, rejected, guideline, TestFlight, beta | release-compliance |
| Keywords: idea, validate, MVP, onboarding, UX, design, accessible, icon, color, roadmap, plan | product-designer |
| Keywords: price, pricing, subscription, trial, paywall, ads, revenue, launch, ASO; spaCy MONEY | growth-advisor |
| Keywords: crash, bug, test, release, privacy, policy, GDPR, COPPA, kids, data safety, terms | release-compliance |
| Keywords: backend, auth, database, push, notification, bill, server, API | mobile-engineer |

Rules:
1. Score each advisor (entity hit = 2, keyword hit = 1). Take the top scorers, **at most 3** (`MAX_EXPERTS`).
2. Single-expert mode: the user picked the expert; skip routing.
3. Nothing scores: route to `product-designer`.
4. The orchestrator is never routed to as an expert; it merges in team mode.

## Scoring the router
Test set: [docs/routing-test-set.json](../../../docs/routing-test-set.json).
- **Pass**: every `must` id is in the routed set (max 3).
- **Precision**: share of routed ids that are in `must ∪ may`.
Report both after any change to this map or to the EntityRuler patterns.
