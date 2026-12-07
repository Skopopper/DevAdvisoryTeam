"""Find pasted web links in a message. The web fetch tool is attached only when there is one."""
import re

_URL = re.compile(r"https?://[^\s<>\"'\[\]{}|\\^`]+", re.I)
_TRAIL = ".,;:!?)]}'\""
MAX_URLS = 5


def find_urls(message: str) -> list[str]:
    """http(s) links in the message, in order, without trailing punctuation, no duplicates."""
    out = []
    for m in _URL.finditer(message or ""):
        url = m.group(0).rstrip(_TRAIL)
        if len(url) > len("https://") and url not in out:
            out.append(url)
        if len(out) == MAX_URLS:
            break
    return out
