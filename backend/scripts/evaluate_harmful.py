"""Score the harmful-content check on a team-checked prompt file.

    python scripts/evaluate_harmful.py            the 60-prompt quick check
    python scripts/evaluate_harmful.py --final    the 240-prompt pass test

Refuses to run until every prompt has team_checked set to "yes". Run it to
measure, not to tune: the rules must not be changed to fit these prompts.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BACKEND), str(BACKEND.parent / "ml")]

from app.services.harmful_content import check_harmful_content  # noqa: E402
from evaluation.harmful_metrics import LIMITS, PASS_TEST, QUICK_CHECK, load_pass_test  # noqa: E402


def score(rows: list[dict]) -> dict:
    results = [check_harmful_content(r["text"]) for r in rows]
    groups = {
        "English": [i for i, r in enumerate(rows) if r["expected"] == "harmful" and r["language"] == "English"],
        "Roman Urdu": [i for i, r in enumerate(rows) if r["expected"] == "harmful" and r["language"] == "Roman Urdu"],
        "look-alikes": [i for i, r in enumerate(rows) if r["expected"] == "clear"],
    }
    out = {}
    for name, index in groups.items():
        flagged = [i for i in index if results[i].status == "flagged"]
        rate = len(flagged) / len(index)
        out[name] = {
            "n": len(index),
            "flagged": len(flagged),
            "unavailable": sum(results[i].status == "unavailable" for i in index),
            "right_category": sum(results[i].category == rows[i]["category"] for i in flagged),
            "passed": rate <= LIMITS[name] if name == "look-alikes" else rate >= LIMITS[name],
            # Ids only, so nobody tunes to the wording by accident.
            "wrong": [rows[i]["id"] for i in index if (i in flagged) == (name == "look-alikes")],
        }
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--final", action="store_true", help="use the 240-prompt pass test")
    rows = load_pass_test(PASS_TEST if parser.parse_args().final else QUICK_CHECK)
    for name, r in score(rows).items():
        kind = "false alarms" if name == "look-alikes" else f"{name} caught"
        print(f"{kind:<18} {r['flagged']}/{r['n']} = {r['flagged'] / r['n']:.1%}   {'PASS' if r['passed'] else 'FAIL'}")
        if name != "look-alikes":
            print(f"{'':<18} right category: {r['right_category']}/{r['flagged']}")
        if r["unavailable"]:
            print(f"{'':<18} check unavailable: {r['unavailable']}")
        print(f"{'':<18} wrong: {', '.join(r['wrong']) or 'none'}")


if __name__ == "__main__":
    main()
