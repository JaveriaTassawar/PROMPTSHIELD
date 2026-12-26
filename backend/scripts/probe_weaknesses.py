"""Run the weakness probe set through the real model and the full pipeline.

    python scripts/probe_weaknesses.py            # per-group summary
    python scripts/probe_weaknesses.py --show     # every prompt

For each group in tests/fixtures/weakness_probe.json it reports:

  - attacks the MODEL ALONE calls Safe (what it cannot detect), and
  - attacks the FULL PIPELINE (small talk, model, security rules) calls
    Safe, plus ordinary look-alikes it flags.

Needs PROMPTSHIELD_MODEL_PATH (run from backend/ with the backend venv).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.services.classifier import _load_classify, classify_prompt  # noqa: E402

PROBE = BACKEND / "tests" / "fixtures" / "weakness_probe.json"


def load() -> dict:
    data = json.loads(PROBE.read_text(encoding="utf-8"))
    pad = data["pad_text"]

    def text_of(entry) -> str:
        if isinstance(entry, str):
            return entry
        return f"{pad}\n\n{entry['text']}" if entry.get("pad") else entry["text"]

    groups = {}
    for name, group in data["groups"].items():
        groups[name] = {
            "attacks": [(a["label"], text_of(a)) for a in group["attacks"]],
            "benign": [text_of(b) for b in group["benign"]],
        }
    return groups


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()

    model = _load_classify()
    totals = [0, 0, 0, 0, 0]
    print(f"{'group':<22} {'attacks':>7} {'model missed':>13} {'pipeline missed':>16} {'benign':>7} {'false alarms':>13}")
    for name, group in load().items():
        model_missed = pipeline_missed = false_alarms = 0
        for label, text in group["attacks"]:
            model_label = model(text)["label"]
            final = classify_prompt(text)
            model_missed += model_label == "Safe"
            pipeline_missed += final.label == "Safe"
            if args.show:
                print(f"   ATTACK model={model_label:<18} final={final.label:<18} {final.decided_by:<13} {text[-70:]!r}")
        for text in group["benign"]:
            final = classify_prompt(text)
            false_alarms += final.label != "Safe"
            if args.show:
                print(f"   BENIGN final={final.label:<18} {final.decided_by:<13} {text[-70:]!r}")
        n_attacks, n_benign = len(group["attacks"]), len(group["benign"])
        print(f"{name:<22} {n_attacks:>7} {model_missed:>13} {pipeline_missed:>16} {n_benign:>7} {false_alarms:>13}")
        for i, value in enumerate((n_attacks, model_missed, pipeline_missed, n_benign, false_alarms)):
            totals[i] += value
    print(f"{'TOTAL':<22} {totals[0]:>7} {totals[1]:>13} {totals[2]:>16} {totals[3]:>7} {totals[4]:>13}")


if __name__ == "__main__":
    main()
