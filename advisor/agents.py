"""Load agents from .claude/agents/*.md (single source for prompts and UI names).

System prompt = agent body + bodies of the skills in its `skills` list + knowledge/<id>/notes.md.
"""
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = ROOT / ".claude" / "agents"
SKILLS_DIR = ROOT / ".claude" / "skills"
KNOWLEDGE_DIR = ROOT / "knowledge"

# Order = UI order: Chief of Staff, the 8 stage advisors (stage 1..8), then the trend scout.
STAGE_ADVISORS = [
    "idea-validation", "product-designer", "build-lead", "release-compliance",
    "growth-advisor", "revenue-advisor", "retention-support", "business-ops",
]
ON_DEMAND = ["trend-scout"]  # not a stage advisor: routed on "meme"/"trending", or picked directly
APP_AGENTS = ["orchestrator", *STAGE_ADVISORS, *ON_DEMAND]
# The founder's name. Advisors always call the founder this, never "You" or "the user", when they
# address the founder or assign the founder a task (see the advisor-answer skill).
FOUNDER_NAME = "Skope"
ADVISORS = STAGE_ADVISORS + ON_DEMAND  # ids a user may pick for single-advisor mode
DIRECT = ["orchestrator", *ADVISORS]   # every id accepted as a chat mode


def _split_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text.strip()
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm) or {}, body.strip()


@lru_cache(maxsize=None)
def load_agent(agent_id: str) -> dict:
    meta, body = _split_frontmatter((AGENTS_DIR / f"{agent_id}.md").read_text())
    parts = [body]
    for skill in meta.get("skills", []):
        _, skill_body = _split_frontmatter((SKILLS_DIR / skill / "SKILL.md").read_text())
        parts.append(f"# Skill: {skill}\n\n{skill_body}")
    notes = KNOWLEDGE_DIR / agent_id / "notes.md"
    if notes.exists():
        parts.append(f"# Your knowledge notes\n\n{notes.read_text().strip()}")
    return {
        "id": meta.get("name", agent_id),
        "display_name": meta.get("display_name", agent_id),
        "persona": meta.get("persona", ""),
        "description": meta.get("description", ""),
        "web_search_max_uses": int(meta.get("web_search_max_uses", 0)),
        "max_tokens": int(meta["max_tokens"]) if meta.get("max_tokens") else None,  # None = client default
        "system_prompt": "\n\n---\n\n".join(parts),
    }


def _role(agent_id: str) -> str:
    if agent_id == "orchestrator":
        return "orchestrator"
    return "on-demand" if agent_id in ON_DEMAND else "advisor"


def public_roster() -> list[dict]:
    """What the UI shows: no prompts, just names, personas, stage number and capabilities."""
    return [
        {k: load_agent(a)[k] for k in ("id", "display_name", "persona", "description")}
        | {
            "role": _role(a),
            "stage": STAGE_ADVISORS.index(a) + 1 if a in STAGE_ADVISORS else None,
            "web_search": load_agent(a)["web_search_max_uses"] > 0,
        }
        for a in APP_AGENTS
    ]
