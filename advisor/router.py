"""Route a message to up to 3 advisors from its NLP analysis.

Rules live in advisor/routing_rules.json (single source; summarized in the routing-map skill):
entity hit = its weight, label hit (e.g. MONEY) = its weight, each distinct keyword = 1.
Keep advisors scoring >= min_score (plus the top scorer), at most max_experts.
The 8 stage advisors score by entities and keywords. The trend scout (Jonas) scores by its own
rule (trend_scout: "meme", "trending"; one hit = its weight). The orchestrator (Chief of Staff)
is the fallback when nothing scores. Planning/ops questions ("where do I start",
"what's next", "next steps") also go to the Chief of Staff alone unless one advisor clearly owns
the topic (score >= planning.override_score).
"""
import re
import json
from pathlib import Path

RULES = json.loads((Path(__file__).resolve().parent / "routing_rules.json").read_text())
TREND = RULES["trend_scout"]
STAGE_ADVISORS = list(RULES["keywords"].keys())
ADVISORS = STAGE_ADVISORS + [TREND["id"]]  # routable ids; ties keep this order


PLANNING = RULES["planning"]
_PLANNING_RE = re.compile(
    r"\b(" + "|".join(re.escape(p) for p in sorted(PLANNING["phrases"], key=len, reverse=True)) + r")\b"
)


def planning_phrase(analysis: dict) -> str | None:
    """The first planning phrase in the message, if any (matched on the original sentences)."""
    text = " ".join(analysis["nltk"]["sentences"]).lower().replace("\u2019", "'")
    m = _PLANNING_RE.search(text)
    return m.group(1) if m else None


def route(analysis: dict, max_experts: int | None = None) -> list[dict]:
    cap = min(max_experts or RULES["max_experts"], RULES["max_experts"])
    scores = {a: 0 for a in ADVISORS}
    reasons = {a: [] for a in ADVISORS}

    seen_ids = set()
    for ent in analysis["spacy"]["entities"]:
        eid = ent.get("id")
        if eid and eid not in seen_ids:
            seen_ids.add(eid)
            for adv, w in RULES["entity_weights"].get(eid, {}).items():
                scores[adv] += w
                reasons[adv].append(f'entity "{ent["text"]}" ({ent["label"]})')
        for adv, w in RULES["label_weights"].get(ent["label"], {}).items():
            scores[adv] += w
            reasons[adv].append(f'{ent["label"]} "{ent["text"]}"')

    words = set(analysis["nltk"]["content_words"]) | set(analysis["spacy"]["lemmas"])
    for adv, kws in RULES["keywords"].items():
        hits = sorted(words.intersection(kws))
        scores[adv] += len(hits)
        if hits:
            reasons[adv].append("keywords: " + ", ".join(hits))
    trend_hits = sorted(words.intersection(TREND["keywords"]))
    if trend_hits:
        scores[TREND["id"]] += TREND["weight"]
        reasons[TREND["id"]].append("trend keywords: " + ", ".join(trend_hits))

    ranked = sorted(ADVISORS, key=lambda a: scores[a], reverse=True)
    phrase = planning_phrase(analysis)
    if phrase and scores[ranked[0]] < PLANNING["override_score"]:
        return [{"id": RULES["fallback"], "score": 0,
                 "reason": f'planning question ("{phrase}"); the Chief of Staff answers'}]
    if scores[ranked[0]] == 0:
        fb = RULES["fallback"]
        return [{"id": fb, "score": 0, "reason": "no specific signals; the Chief of Staff answers"}]

    picked = [a for a in ranked if scores[a] >= RULES["min_score"] or a == ranked[0]]
    picked = [a for a in picked if scores[a] > 0][:cap]
    return [{"id": a, "score": scores[a], "reason": "; ".join(reasons[a])} for a in picked]
