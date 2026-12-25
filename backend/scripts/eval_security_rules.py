"""Measure the hybrid security rules on the dataset splits.

    python scripts/eval_security_rules.py              # validation split
    python scripts/eval_security_rules.py --split test # held-out test split
    python scripts/eval_security_rules.py --show 40    # print flagged Safe rows

Reports, per split (real-world rows, is_synthetic=False, as in the model
card's headline numbers):

  - Safe prompts a rule flags   -> false positives the rules could add.
    The model has the final say only when it says Safe, so the real cost
    is the subset the model ALSO called Safe; --model runs the model on
    just those rows to measure it.
  - Attack prompts a rule flags -> how much of each attack class the rules
    recognise on their own.

Run from backend/ with the backend venv. The splits live in
ml/data/processed/ (not in git; see SETUP.md).
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.services.security_rules import check  # noqa: E402

DATA = BACKEND.parent / "ml" / "data" / "processed"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="val", choices=["val", "test"])
    parser.add_argument("--show", type=int, default=0, help="print N flagged Safe rows")
    parser.add_argument("--model", action="store_true", help="run the model on flagged rows")
    parser.add_argument("--all-rows", action="store_true", help="include synthetic rows")
    args = parser.parse_args()

    frame = pd.read_parquet(DATA / f"{args.split}.parquet")
    if not args.all_rows:
        frame = frame[~frame["is_synthetic"]]

    frame = frame.assign(match=frame["text"].map(check))
    flagged = frame[frame["match"].notna()]

    print(f"split={args.split} rows={len(frame)}")
    for label, group in frame.groupby("label_3class"):
        hits = group["match"].notna().sum()
        print(f"  {label:<20} {hits:>6} / {len(group):<6} flagged ({hits / len(group):.2%})")

    safe_hits = flagged[flagged["label_3class"] == "Safe"]
    print("\nSafe rows flagged, by rule:")
    for rule, count in Counter(m.rule_id for m in safe_hits["match"]).most_common():
        print(f"  {rule:<22} {count}")
    print("Safe rows flagged, by source:")
    for source, count in Counter(safe_hits["source"]).most_common():
        print(f"  {source:<22} {count}")

    if args.model:
        from app.services.classifier import _load_classify

        classify = _load_classify()
        model_labels = [classify(text)["label"] for text in flagged["text"]]
        flagged = flagged.assign(model=model_labels)
        missed = flagged[(flagged["model"] == "Safe")]
        safe = frame["label_3class"] == "Safe"
        print("\nWith the model (rules only act when the model says Safe):")
        added_fp = (missed["label_3class"] == "Safe").sum()
        print(f"  new false positives  {added_fp} / {safe.sum()} Safe rows ({added_fp / safe.sum():.3%})")
        for label in ("Direct Jailbreak", "Indirect Injection"):
            caught = (missed["label_3class"] == label).sum()
            print(f"  {label:<20} model said Safe, rule caught: {caught}")
        safe_hits = missed[missed["label_3class"] == "Safe"]
        print("  new false positives, by source:")
        for source, count in Counter(safe_hits["source"]).most_common():
            print(f"    {source:<22} {count}")

    for _, row in safe_hits.head(args.show).iterrows():
        text = row["text"].replace("\n", " ")[:220]
        print(f"\n[{row['match'].rule_id}] ({row['source']}) {text}")


if __name__ == "__main__":
    main()
