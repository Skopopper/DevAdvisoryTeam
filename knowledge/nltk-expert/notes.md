# Notes: nltk-expert (Mateus Oliveira)

Fetched 2026-12-02.

1. The signature is `word_tokenize(text, language='english', preserve_line=False)`. It uses an improved `TreebankWordTokenizer` together with `PunktSentenceTokenizer`. [source](https://www.nltk.org/api/nltk.tokenize.html)
2. `preserve_line=True` skips sentence splitting before word tokenizing. [source](https://www.nltk.org/api/nltk.tokenize.html)
3. `sent_tokenize(text, language='english')` uses `PunktSentenceTokenizer`. `language` names the model in the Punkt corpus. [source](https://www.nltk.org/api/nltk.tokenize.html)
4. `word_tokenize` needs the Punkt sentence models installed. `wordpunct_tokenize` is a regex-only alternative that needs no data, but it splits "$3.88" into `$`, `3`, `.`, `88`. [source](https://www.nltk.org/api/nltk.tokenize.html)
5. `word_tokenize` keeps "$3.88" as `$` + `3.88`, so prices stay usable as keywords. [source](https://www.nltk.org/api/nltk.tokenize.html)
6. `TweetTokenizer` / `casual_tokenize` handle social-media text (handles, repeated letters). Consider them if users type casually. [source](https://www.nltk.org/api/nltk.tokenize.html)
7. Tokenizers can return character spans (`span_tokenize`). These are useful for highlighting keywords in the UI. [source](https://www.nltk.org/api/nltk.tokenize.html)
8. Install data with `nltk.download(...)` or `python -m nltk.downloader`. `-d` sets a custom folder, and when you use one you must point `NLTK_DATA` at it (or add it to `nltk.data.path`). [source](https://www.nltk.org/data.html)
9. The default system location on a Mac is `/usr/local/share/nltk_data`. If none exists, the downloader creates a folder in the user's home directory. Neither exists on Vercel, hence the bundled `nltk_data/`. [source](https://www.nltk.org/data.html)
10. The constructor is `SentimentIntensityAnalyzer(lexicon_file='sentiment/vader_lexicon.zip/vader_lexicon/vader_lexicon.txt')`, so the `vader_lexicon` resource must be in the data path. [source](https://www.nltk.org/api/nltk.sentiment.vader.html)
11. The compound score is normalized to -1..1 by `normalize(score, alpha=15)`. [source](https://www.nltk.org/api/nltk.sentiment.vader.html)
12. `pos`, `neu` and `neg` are the proportions of text in each category and sum to about 1. `compound` is the single overall score. [source](https://github.com/cjhutto/vaderSentiment)
13. Recommended thresholds: positive if compound ≥ 0.05, negative if ≤ -0.05, neutral in between. [source](https://github.com/cjhutto/vaderSentiment)
14. VADER is tuned for social-media-style text. It amplifies sentiment for "!", ALL CAPS and degree words, weighs the clause after "but", flips on negation, and understands slang ("sux") and emojis. [source](https://github.com/cjhutto/vaderSentiment)
