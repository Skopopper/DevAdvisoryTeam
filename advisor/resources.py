"""Parse docs/resources.md into sections of links for the Resources page."""
import re
from functools import lru_cache
from pathlib import Path

RESOURCES_MD = Path(__file__).resolve().parent.parent / "docs" / "resources.md"
LINK = re.compile(r"^- \[(?P<title>[^\]]+)\]\((?P<url>https?://[^)]+)\)")


@lru_cache(maxsize=1)
def load_resources() -> list[dict]:
    sections: list[dict] = []
    for line in RESOURCES_MD.read_text().splitlines():
        if line.startswith("## "):
            sections.append({"title": line[3:].strip(), "links": []})
        elif (m := LINK.match(line.strip())) and sections:
            sections[-1]["links"].append(m.groupdict())
    return [s for s in sections if s["links"]]
