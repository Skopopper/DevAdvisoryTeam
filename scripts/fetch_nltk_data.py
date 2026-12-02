"""Download the three NLTK packages the app needs into ./nltk_data (then commit that folder).

Run once:  python scripts/fetch_nltk_data.py
If it fails with CERTIFICATE_VERIFY_FAILED on macOS, run:
    SSL_CERT_FILE=$(python -m certifi) python scripts/fetch_nltk_data.py
"""
from pathlib import Path

import nltk

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "nltk_data"
PACKAGES = ["punkt_tab", "stopwords", "vader_lexicon"]

for pkg in PACKAGES:
    nltk.download(pkg, download_dir=str(TARGET), quiet=True, raise_on_error=True)

# The extracted folders are enough; the .zip copies only double the size.
# vader_lexicon is the exception: NLTK loads it from the zip path, so keep that one.
for z in TARGET.rglob("*.zip"):
    if z.name != "vader_lexicon.zip":
        z.unlink()

# English only: drop the other languages' tokenizer models and stopword lists.
import shutil
for d in (TARGET / "tokenizers" / "punkt_tab").iterdir():
    if d.is_dir() and d.name != "english":
        shutil.rmtree(d)
for f in (TARGET / "corpora" / "stopwords").iterdir():
    if f.is_file() and f.name not in ("english", "README"):
        f.unlink()

size = sum(f.stat().st_size for f in TARGET.rglob("*") if f.is_file())
print(f"nltk_data ready: {size / 1e6:.1f} MB in {TARGET}")
