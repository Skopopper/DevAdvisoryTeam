# Notes: spacy-expert (Yuki Tanaka)

Fetched 2026-12-02.

1. `en_core_web_sm` is at version 3.8.0. The model page lists its size as 12 MB; we measured about 15 MB installed. [source](https://spacy.io/models/en#en_core_web_sm)
2. Its components are `tok2vec`, `tagger`, `parser`, `senter`, `ner`, `attribute_ruler` and `lemmatizer`. It has no word vectors (0 keys), so `similarity()` won't be meaningful. [source](https://spacy.io/models/en#en_core_web_sm)
3. Built-in NER labels: CARDINAL, DATE, EVENT, FAC, GPE, LANGUAGE, LAW, LOC, MONEY, NORP, ORDINAL, ORG, PERCENT, PERSON, PRODUCT, QUANTITY, TIME, WORK_OF_ART. **Note:** `LANGUAGE` already exists (human languages), so our custom label for Swift/Kotlin is named `PROG_LANG` to avoid the clash. [source](https://spacy.io/models/en#en_core_web_sm)
4. NER accuracy is about 0.84 precision, recall and F (trained on OntoNotes 5). It won't know app-dev terms, which is why we use the ruler. [source](https://spacy.io/models/en#en_core_web_sm)
5. Add the ruler with `nlp.add_pipe("entity_ruler", before="ner")`. Placed before `ner`, the statistical recognizer respects the ruler's spans and predicts around them. [source](https://spacy.io/usage/rule-based-matching#entityruler)
6. Placed after `ner`, the ruler only adds spans that don't overlap existing entities, unless `overwrite_ents=True`. [source](https://spacy.io/usage/rule-based-matching#entityruler)
7. Config defaults: `phrase_matcher_attr=None`, `validate=False`, `overwrite_ents=False`, `ent_id_sep="||"`. [source](https://spacy.io/api/entityruler)
8. A pattern is a phrase pattern (a string, exact text) or a token pattern (a list of dicts), e.g. `[{"LOWER": "san"}, {"LOWER": "francisco"}]`. [source](https://spacy.io/api/entityruler)
9. If a pattern has an `id`, the matched entity's `ent_id_` is set to it. That is our routing key. [source](https://spacy.io/usage/rule-based-matching#entityruler)
10. Save and load patterns as JSONL (one pattern per line) with `ruler.to_disk("patterns.jsonl")` and `.from_disk(...)`. [source](https://spacy.io/usage/rule-based-matching#entityruler)
11. Useful token attributes are `LOWER`, `LEMMA`, `POS`, `IS_DIGIT`, `LIKE_NUM` and `ENT_TYPE`. The operators `?`, `+`, `*` and `{n,m}` handle optional words (e.g. "React (Native)?"). [source](https://spacy.io/usage/rule-based-matching#entityruler)
12. For case-insensitive phrase patterns, set `phrase_matcher_attr` to `LOWER`. [source](https://spacy.io/usage/rule-based-matching#entityruler)
13. Noun chunks are flat "base noun phrases" with a noun head, read from `doc.noun_chunks`. Each has `.root`, `.root.dep_` and `.root.head`. [source](https://spacy.io/usage/linguistic-features)
14. `doc.ents` is a sequence of `Span`s. To set entities by hand, use `doc.set_ents` or assign a full list to `doc.ents`. You can't write `token.ent_type` directly. [source](https://spacy.io/usage/linguistic-features)
15. Use `spacy.load("en_core_web_sm", disable=[...])` to drop unused components, and `nlp.pipe(texts)` to batch-process, e.g. the routing test set. [source](https://spacy.io/usage/linguistic-features)
