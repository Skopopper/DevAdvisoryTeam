---
name: nlp-signals
description: How to read the NLTK + spaCy analysis attached to each user message (keywords, entities with ids, noun chunks, VADER sentiment). Use when routing a question, explaining the analysis panel, or adjusting tone to the user's mood.
---

# Reading the NLP analysis

Every message arrives with an `analysis` object built by NLTK and spaCy:

| Field | From | Meaning |
|---|---|---|
| `keywords` | NLTK `FreqDist` on tokens minus stopwords | Up to 8 most frequent content words |
| `sentiment.compound` | NLTK VADER | -1..1. `>= 0.05` positive, `<= -0.05` negative, otherwise neutral |
| `entities` | spaCy `doc.ents` + EntityRuler | `(text, label, id)`. Custom labels: PLATFORM, PROG_LANG, FRAMEWORK, STORE, BACKEND, AI_TOOL, AD_NETWORK, PAYMENTS, ANALYTICS, PRIVACY_FW, SOCIAL, DESIGN_TOOL, BIZ |
| `noun_chunks` | spaCy `doc.noun_chunks` | Topic phrases, e.g. "the App Store review" |

Rules:
- Entity `id` values (e.g. `flutter`, `app_store`) are the strongest routing signal; see the `routing-map` skill.
- Built-in spaCy labels MONEY and DATE hint at pricing and timeline questions.
- If `sentiment.compound <= -0.05`, open with one short line acknowledging the frustration, then go straight to the fix. Never mention the score itself in an answer.
- No entities and no matching keywords: the Chief of Staff (`orchestrator`) answers with next steps.

Details: [docs/01-nltk.md](../../../docs/01-nltk.md), [docs/02-spacy.md](../../../docs/02-spacy.md).
