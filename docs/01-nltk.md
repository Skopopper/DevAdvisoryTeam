# 1. NLTK: what it does best for analyzing a user's question

NLTK is a teaching-friendly toolkit of separate, transparent functions. Each step is easy to show on screen and explain in a report. In this app it handles the **lexical** layer: tokens, stopwords, sentiment, and keywords.

| Job | Function(s) | Data package | Why it helps routing |
|---|---|---|---|
| Sentence / word tokenizing | `nltk.sent_tokenize`, `nltk.word_tokenize` | `punkt_tab` | Splits multi-part questions; counts tokens for the UI |
| Stopword removal | `nltk.corpus.stopwords.words("english")` | `stopwords` | Leaves the content words that carry the topic |
| Sentiment | `nltk.sentiment.SentimentIntensityAnalyzer().polarity_scores(text)` | `vader_lexicon` | Frustrated/urgent users (compound ≤ −0.05) can get a calmer tone or a QA/support expert added |
| Keywords | `nltk.FreqDist(tokens).most_common(n)` | none | Top terms matched against each expert's keyword list |
| Phrases (optional) | `nltk.collocations.BigramCollocationFinder` | none | Catches "push notifications", "free trial" |
| Normalizing (optional) | `nltk.stem.WordNetLemmatizer` / `PorterStemmer` | `wordnet` (lemmatizer only) | "subscriptions" → "subscription" before keyword match |

**VADER** is a lexicon and rule-based model built for short, informal text, which suits chat messages. Its `compound` score is in [−1, 1]. The usual cut-offs are ≥ 0.05 positive, ≤ −0.05 negative, and neutral in between.

## Minimal pipeline (tested locally with NLTK 3.10.4)

```python
import nltk
from nltk.corpus import stopwords
from nltk.sentiment import SentimentIntensityAnalyzer

nltk.data.path.insert(0, "nltk_data")          # bundled folder, see 03-vercel-deployment.md
STOP = set(stopwords.words("english"))
SIA = SentimentIntensityAnalyzer()

def nltk_analyze(text: str) -> dict:
    tokens = nltk.word_tokenize(text)
    words = [t.lower() for t in tokens if t.isalpha()]
    content = [w for w in words if w not in STOP]
    return {
        "sentences": nltk.sent_tokenize(text),
        "token_count": len(tokens),
        "keywords": nltk.FreqDist(content).most_common(8),
        "sentiment": SIA.polarity_scores(text),   # neg / neu / pos / compound
    }
```

Example: *"I am frustrated: my Flutter app keeps getting rejected by the App Store review."* gives compound **−0.77** (negative) and the keywords `app, frustrated, flutter, …`.

**Limits:** NLTK does not know that "App Store" or "React Native" is one unit, and its keywords are only word counts. spaCy covers this (see [02-spacy.md](02-spacy.md)).

Sources: [NLTK book ch. 1–3](https://www.nltk.org/book/), [nltk.tokenize](https://www.nltk.org/api/nltk.tokenize.html), [nltk.sentiment.vader](https://www.nltk.org/api/nltk.sentiment.vader.html), [NLTK data](https://www.nltk.org/data.html), [VADER README (thresholds)](https://github.com/cjhutto/vaderSentiment#about-the-scoring).
