"""Message analysis: NLTK (lexical layer) + spaCy (structure layer).

Models load once at import, so warm Vercel invocations reuse them.
Output keys are documented in .claude/skills/nlp-signals/SKILL.md; keep them stable.
"""
from pathlib import Path

import nltk
import spacy
from nltk.corpus import stopwords
from nltk.sentiment import SentimentIntensityAnalyzer

ROOT = Path(__file__).resolve().parent.parent
nltk.data.path.insert(0, str(ROOT / "nltk_data"))  # bundled; never download at runtime

STOP = set(stopwords.words("english"))
SIA = SentimentIntensityAnalyzer()

NLP = spacy.load("en_core_web_sm")
_ruler = NLP.add_pipe("entity_ruler", before="ner")  # before ner: our labels win on overlaps
_ruler.from_disk(ROOT / "advisor" / "patterns.jsonl")


def sentiment_label(compound: float) -> str:
    if compound >= 0.05:
        return "positive"
    if compound <= -0.05:
        return "negative"
    return "neutral"


def nltk_analyze(text: str) -> dict:
    tokens = nltk.word_tokenize(text)
    words = [t.lower() for t in tokens if t.isalpha()]
    content = [w for w in words if w not in STOP]
    scores = SIA.polarity_scores(text)
    return {
        "sentences": nltk.sent_tokenize(text),
        "tokens": tokens,
        "token_count": len(tokens),
        "stopwords_removed": len(words) - len(content),
        "content_words": content,
        "keywords": nltk.FreqDist(content).most_common(8),
        "sentiment": {**scores, "label": sentiment_label(scores["compound"])},
    }


def spacy_analyze(text: str) -> dict:
    doc = NLP(text)
    return {
        "entities": [
            {"text": e.text, "label": e.label_, "id": e.ent_id_ or None}
            for e in doc.ents
        ],
        "noun_chunks": [c.text for c in doc.noun_chunks if c.root.pos_ != "PRON"],
        "lemmas": [t.lemma_.lower() for t in doc if t.is_alpha and not t.is_stop],
    }


def analyze(text: str) -> dict:
    return {"nltk": nltk_analyze(text), "spacy": spacy_analyze(text)}
