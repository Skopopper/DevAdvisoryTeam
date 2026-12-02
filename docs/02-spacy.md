# 2. spaCy: what it does best here

spaCy is a production pipeline. One `nlp(text)` call runs tokenizing, POS tagging, dependency parsing, lemmatizing, and NER together. Its strength is **structure**: which spans are entities and which phrases are the topic. NLTK does not provide this.

| Feature | API | Use in this app |
|---|---|---|
| Named entities | `doc.ents` → `ent.text`, `ent.label_` | Built-in labels such as ORG, PRODUCT, MONEY, DATE ("$4.99", "next month") hint at pricing and timeline questions |
| Noun chunks | `doc.noun_chunks` | Topic phrases ("my Flutter app", "the App Store review"). Show them as chips in the UI |
| Lemmas / POS | `token.lemma_`, `token.pos_` | Match "rejected" and "rejection" to the same keyword; find the main verb (fix, price, launch) |
| Custom entities | `EntityRuler` (`"entity_ruler"` pipe) | Marks app-dev terms as entities with your own labels |

The model `en_core_web_sm` (v3.8.0, about 15 MB installed) loads in about 0.75 s on a Mac. Its pipes are `tok2vec, tagger, parser, attribute_ruler, lemmatizer, ner`.

## EntityRuler for app-dev terms

Statistical NER does not reliably tag "Flutter" or "App Store". The EntityRuler adds exact phrase or token patterns. Add it **before `ner`** so your labels win on overlapping spans. Use `id` to normalize spelling variants (`RN`, `react-native`) to one key the router can use.

```python
import spacy

nlp = spacy.load("en_core_web_sm")
ruler = nlp.add_pipe("entity_ruler", before="ner")
ruler.add_patterns([
    {"label": "PLATFORM",  "pattern": [{"LOWER": "ios"}],                       "id": "ios"},
    {"label": "PLATFORM",  "pattern": [{"LOWER": "android"}],                   "id": "android"},
    {"label": "PROG_LANG", "pattern": [{"LOWER": "swift"}],                     "id": "swift"},
    {"label": "PROG_LANG", "pattern": [{"LOWER": "kotlin"}],                    "id": "kotlin"},
    {"label": "FRAMEWORK", "pattern": [{"LOWER": "flutter"}],                   "id": "flutter"},
    {"label": "FRAMEWORK", "pattern": [{"LOWER": "react"}, {"LOWER": "native"}], "id": "react_native"},
    {"label": "STORE",     "pattern": [{"LOWER": "app"}, {"LOWER": "store"}],    "id": "app_store"},
    {"label": "STORE",     "pattern": [{"LOWER": "google"}, {"LOWER": "play"}],  "id": "google_play"},
    {"label": "BACKEND",   "pattern": [{"LOWER": "firebase"}],                  "id": "firebase"},
])

doc = nlp("My Flutter app keeps getting rejected by the App Store review.")
[(e.text, e.label_, e.ent_id_) for e in doc.ents]
# [('Flutter', 'FRAMEWORK', 'flutter'), ('App Store', 'STORE', 'app_store')]
[c.text for c in doc.noun_chunks]
# ['my Flutter app', 'the App Store review']
```

Notes:
- Programming languages use the custom label `PROG_LANG`, because `en_core_web_sm` already has a built-in `LANGUAGE` label for human languages (English, Spanish).
- `LOWER` token patterns match regardless of case. A plain string pattern (`"pattern": "Firebase"`) matches exact text only.
- Keep the patterns in a JSONL file. The app's patterns are in `advisor/patterns.jsonl`.
- Custom labels beyond the original five: `AI_TOOL` (Cursor, Lovable, Replit, Claude Code…), `AD_NETWORK` (AdMob, AppLovin MAX, Unity Ads, Meta Audience Network), `PAYMENTS` (Stripe, RevenueCat), `ANALYTICS` (Mixpanel, Firebase Analytics), `PRIVACY_FW` (ATT, IDFA, SKAdNetwork), `SOCIAL` (TikTok, Instagram, Product Hunt), `DESIGN_TOOL` (Figma) and `BIZ` (LLC, EIN, D-U-N-S, W-8BEN, VAT). Some are also ordinary words ("cursor", "lovable", "bolt"), so expect the odd false positive.
- Routing: entity ids map to advisors (`swift → build-lead`, `ad_network → revenue-advisor`, `llc → business-ops`, `app_store → growth-advisor + release-compliance`). NLTK keyword matches are added on top, then the top 1–3 advisors are picked. See `advisor/routing_rules.json` and the `routing-map` skill.

Sources: [spaCy 101](https://spacy.io/usage/spacy-101), [Linguistic features (NER, noun chunks)](https://spacy.io/usage/linguistic-features), [Rule-based matching / EntityRuler](https://spacy.io/usage/rule-based-matching#entityruler), [EntityRuler API](https://spacy.io/api/entityruler), [en_core_web_sm](https://spacy.io/models/en#en_core_web_sm).
