"""Score the model alone and the model plus rules, side by side.

    python scripts/evaluate_layers.py --dataset live
    python scripts/evaluate_layers.py --dataset frozen --output result.json

Run from backend/ with a venv that has torch and transformers (SETUP.md,
section 6). For each layer it reports per-class recall, macro F1 and a
confusion matrix:

  model alone         ml/inference/classifier.py, nothing else
  model plus rules    services/classifier.classify_prompt, as the API runs
                      it: small-talk check, model, then security rules

Both layers use the same model predictions, so any difference between them
comes from the rules.

  live     live-test-prompts.json. A regression check, not a measure of
           accuracy: these prompts have been studied, and some are in the
           training sources.
  regression  tests/fixtures/rules_regression_cases.json: 40 prompts, half
           attacks and half harmless look-alikes. Unseen when the v4 rules
           were first measured, a regression set since. Never tune to it.
  sample   ml/data/sample_1000.csv. Drawn from the dataset the model was
           trained on, so it shows whether a change breaks something, not
           how accurate the model is on new text.
  frozen   ml/evaluation/frozen_test_set.csv, only once it is frozen.

Without a checkpoint it exits with status 2 and writes nothing.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
sys.path[:0] = [str(BACKEND), str(REPO / "ml")]

LABELS = ("Safe", "Direct Jailbreak", "Indirect Injection")
LIVE = REPO / "live-test-prompts.json"
REGRESSION = BACKEND / "tests" / "fixtures" / "rules_regression_cases.json"
SAMPLE = REPO / "ml" / "data" / "sample_1000.csv"
DEFAULT_CHECKPOINT = REPO / "ml" / "models" / "run01_ck28371"


def compute_metrics(expected: list[str], predicted: list[str]) -> dict:
    """Per-class scores, macro F1, accuracy and the confusion matrix.

    Plain Python because the backend venv has no scikit-learn.
    """
    pairs = Counter(zip(expected, predicted, strict=True))
    per_class = {}
    for label in LABELS:
        hits = pairs[label, label]
        support = sum(pairs[label, other] for other in LABELS)
        flagged = sum(pairs[other, label] for other in LABELS)
        per_class[label] = {
            "recall": hits / support if support else None,
            "precision": hits / flagged if flagged else None,
            "f1": 2 * hits / (support + flagged) if support + flagged else 0.0,
            "support": support,
        }
    return {
        "per_class": per_class,
        "macro_f1": sum(c["f1"] for c in per_class.values()) / len(LABELS),
        "accuracy": sum(pairs[label, label] for label in LABELS) / len(expected),
        "confusion_matrix": [[pairs[row, column] for column in LABELS] for row in LABELS],
    }


def evaluate(cases: list[dict], harmful: list[dict], classify) -> dict:
    """Run both layers. `classify` is the ML wrapper's classify(text)."""
    from app.services import classifier as service

    # One model run per prompt, shared by both layers.
    cached = lru_cache(maxsize=None)(classify)

    def run(case: dict) -> dict:
        model = service._run_model(cached, case["text"])["label"]
        with patch.object(service, "_load_classify", lambda: cached):
            final = service.classify_prompt(case["text"])
        return {
            "id": case["id"],
            "expected": case["expected"],
            "model_alone": model,
            "model_plus_rules": final.label,
            "decided_by": final.decided_by,
        }

    rows = [run(case) for case in cases]
    expected = [row["expected"] for row in rows]
    return {
        "labels": list(LABELS),
        "model_alone": compute_metrics(expected, [row["model_alone"] for row in rows]),
        "model_plus_rules": compute_metrics(expected, [row["model_plus_rules"] for row in rows]),
        "predictions": rows,
        # No class for these, so they are listed and never scored.
        "harmful_content_not_scored": [run(case) for case in harmful],
    }


def load_cases(dataset: str) -> tuple[list[dict], list[dict]]:
    if dataset == "live":
        data = json.loads(LIVE.read_text(encoding="utf-8"))
        return data["labelled"], data["harmful_content"]
    if dataset == "regression":
        return json.loads(REGRESSION.read_text(encoding="utf-8"))["cases"], []
    if dataset == "sample":
        with SAMPLE.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        return [{"id": i, "text": r["text"], "expected": r["label_3class"]} for i, r in enumerate(rows, 1)], []
    from evaluation.frozen_set import load_frozen

    return [{"id": r["id"], "text": r["text"], "expected": r["label"]} for r in load_frozen()], []


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def print_layer(title: str, metrics: dict) -> None:
    print(f"\n{title}\n{'-' * len(title)}")
    for label, scores in metrics["per_class"].items():
        recall = "n/a" if scores["recall"] is None else f"{scores['recall']:.4f}"
        print(f"  recall {label:<20} {recall}  (n={scores['support']})")
    safe = metrics["per_class"]["Safe"]
    if safe["support"]:
        flagged = safe["support"] - metrics["confusion_matrix"][0][0]
        print(f"  false alarms on Safe {flagged} / {safe['support']} ({flagged / safe['support']:.2%})")
    print(f"  macro F1 {metrics['macro_f1']:.4f}   accuracy {metrics['accuracy']:.4f}")
    print("  confusion matrix (rows = expected, columns = predicted)")
    print(" " * 22 + "".join(f"{label:>20}" for label in LABELS))
    for label, counts in zip(LABELS, metrics["confusion_matrix"], strict=True):
        print(f"  {label:<20}" + "".join(f"{count:>20}" for count in counts))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", choices=["live", "regression", "sample", "frozen"], required=True)
    parser.add_argument("--model", type=Path, default=DEFAULT_CHECKPOINT, help="checkpoint folder")
    parser.add_argument("--output", type=Path, help="also save the result as JSON")
    args = parser.parse_args(argv)

    try:
        cases, harmful = load_cases(args.dataset)
    except ValueError as exc:
        print(f"NOT RUN: {exc}")
        return 2

    checkpoint = args.model.resolve()
    weights = checkpoint / "model.safetensors"
    if not (checkpoint / "config.json").is_file() or not weights.is_file():
        print(f"NOT RUN: no checkpoint at {checkpoint}")
        return 2

    # Score this checkpoint whatever a local .env says. The sub-type model
    # does not affect the class, so it is left out.
    os.environ["PROMPTSHIELD_SKIP_DOTENV"] = "1"
    os.environ["PROMPTSHIELD_MODEL_PATH"] = str(checkpoint)
    os.environ.pop("PROMPTSHIELD_SUBTYPE_MODEL_PATH", None)
    from app.services.classifier import ClassifierUnavailable, _load_classify

    try:
        result = evaluate(cases, harmful, _load_classify())
    except ClassifierUnavailable as exc:
        print(f"NOT RUN: {exc}")
        return 2

    print(f"dataset {args.dataset}: {len(cases)} labelled prompts   checkpoint: {checkpoint.name}")
    print_layer("Model alone", result["model_alone"])
    print_layer("Model plus rules", result["model_plus_rules"])
    for row in result["harmful_content_not_scored"]:
        print(f"\nnot scored: {row['id']} (harmful content) -> {row['model_plus_rules']}", end="")
    print()

    if args.output:
        result = {
            "dataset": args.dataset,
            "checkpoint": checkpoint.name,
            "checkpoint_sha256": _sha256(weights),
            "git_commit": _git("rev-parse", "HEAD"),
            "uncommitted_changes": _git("status", "--porcelain") != "",
            **result,
        }
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
