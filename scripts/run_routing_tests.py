"""Run the routing test set (docs/routing-test-set.json) through NLP + router. No API calls.

Pass  = every `must` advisor is in the routed set (max 3).
Precision = share of routed advisors that are in must ∪ may.
Usage: python scripts/run_routing_tests.py [-v]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor.nlp import analyze  # noqa: E402
from advisor.router import route  # noqa: E402

verbose = "-v" in sys.argv
cases = json.loads((ROOT / "docs" / "routing-test-set.json").read_text())
passed, routed_total, routed_ok = 0, 0, 0
ORIGINAL = 45  # #1-45: the original set; #46+ added in v2 (trend scout: memes / trending)
passed_original = 0

for c in cases:
    got = [r["id"] for r in route(analyze(c["question"]))]
    ok = set(c["must"]) <= set(got)
    allowed = set(c["must"]) | set(c["may"])
    passed += ok
    passed_original += ok and c["id"] <= ORIGINAL
    routed_total += len(got)
    routed_ok += sum(g in allowed for g in got)
    if verbose or not ok:
        mark = "PASS" if ok else "FAIL"
        print(f"{mark} #{c['id']:>2}  got={got}  must={c['must']}  may={c['may']}")

n = len(cases)
print(f"\nPass rate: {passed}/{n} = {passed / n:.0%}")
print(f"  original set #1-{ORIGINAL}: {passed_original}/{ORIGINAL}; trend-scout additions: {passed - passed_original}/{n - ORIGINAL}")
print(f"Precision: {routed_ok}/{routed_total} = {routed_ok / routed_total:.0%}")
sys.exit(0 if passed == n else 1)
