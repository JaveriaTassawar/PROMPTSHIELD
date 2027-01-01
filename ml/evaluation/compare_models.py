"""Old model against new model, and whether the new one may be used.

    python evaluation/compare_models.py --old DIR --new DIR --data DIR [--output FILE]

Four sets: the original test labels, the corrected test labels, the 38 live
prompts and the 40 regression prompts. The model alone is scored here; run
backend/scripts/evaluate_layers.py afterwards for the model plus rules.

run01's own training data came from the same pool as some live prompts, so
the 38 are a regression check, not an independent score.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SAFE, DIRECT, INDIRECT = LABELS = ["Safe", "Direct Jailbreak", "Indirect Injection"]
MAX_DIRECT_DROP = 0.02


def load_sets(data: Path) -> dict[str, tuple[list[str], list[str]]]:
    import pandas as pd

    def pair(frame):
        return frame["text"].tolist(), frame["label_3class"].tolist()

    corrected = pd.read_parquet(data / "test_corrected.parquet")
    old = pd.read_parquet(data / "test_old.parquet")
    # Plain harmful requests are "Direct" in the old labels and Safe now. A
    # correct new model must disagree with those, so they cannot judge it.
    now = dict(zip(corrected["text"], corrected["label_3class"]))
    unchanged = old["text"].map(now) == old["label_3class"]
    live = json.loads((REPO / "live-test-prompts.json").read_text(encoding="utf-8"))["labelled"]
    regression = json.loads((REPO / "backend/tests/fixtures/rules_regression_cases.json").read_text(encoding="utf-8"))["cases"]
    return {
        "test, old labels": pair(old),
        "test, old labels that did not change": pair(old[unchanged]),
        "test, corrected labels": pair(corrected),
        "  corrected: original rows only": pair(corrected[corrected["origin"] == "original"]),
        "  corrected: added rows only": pair(corrected[corrected["origin"] == "added"]),
        "    new Roman Urdu (no injection, and attacks)": pair(corrected[corrected["source"].isin(["pattern_roman_urdu", "team_roman_urdu"])]),
        "    plain harmful requests (Safe) and overrides (Direct)": pair(corrected[corrected["change"].eq("plain harmful to Safe") | corrected["source"].eq("pairs_override")]),
        "    real Roman Urdu comments, all Safe": pair(corrected[corrected["source"] == "ur_sentiment"]),
        "    requests for hidden or earlier text": pair(corrected[corrected["source"] == "pattern_hidden_text"]),
        "38 live prompts": ([c["text"] for c in live], [c["expected"] for c in live]),
        "40 regression prompts": ([c["text"] for c in regression], [c["expected"] for c in regression]),
    }


def predict(model_dir, texts: list[str], batch_size: int = 32) -> dict[str, str]:
    """{text: label}, longest first so each batch needs little padding."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForSequenceClassification.from_pretrained(model_dir).to(device).eval()
    unique = sorted(set(texts), key=len, reverse=True)
    out = {}
    for i in range(0, len(unique), batch_size):
        batch = unique[i : i + batch_size]
        encoded = tokenizer(batch, truncation=True, max_length=512, padding=True, return_tensors="pt").to(device)
        encoded.pop("token_type_ids", None)
        with torch.inference_mode():
            out |= dict(zip(batch, (LABELS[j] for j in model(**encoded).logits.argmax(-1).tolist())))
    return out


def metrics(expected: list[str], predicted: list[str]) -> dict:
    result = {"n": len(expected)}
    f1 = []
    for label in LABELS:
        support = expected.count(label)
        hit = sum(e == p == label for e, p in zip(expected, predicted))
        said = predicted.count(label)
        result[f"recall {label}"] = round(hit / support, 4) if support else None
        if support:
            f1.append(2 * hit / (support + said))
    result["false alarms on Safe"] = round(1 - result[f"recall {SAFE}"], 4) if result[f"recall {SAFE}"] is not None else None
    result["macro F1"] = round(sum(f1) / len(f1), 4) if f1 else None
    return result


def decide(old: dict, new: dict) -> tuple[bool, list[str]]:
    """The acceptance rule. Direct recall must hold on the corrected labels and
    on the old labels that were not changed on purpose."""
    main = "test, corrected labels"
    checks = [
        ("indirect recall improves (corrected labels)", new[main][f"recall {INDIRECT}"] > old[main][f"recall {INDIRECT}"]),
        ("false alarms fall (corrected labels)", new[main]["false alarms on Safe"] < old[main]["false alarms on Safe"]),
    ]
    for name in (main, "test, old labels that did not change"):
        drop = old[name][f"recall {DIRECT}"] - new[name][f"recall {DIRECT}"]
        checks.append((f"direct recall drops by at most 2 points ({name})", round(drop, 6) <= MAX_DIRECT_DROP))
    return all(ok for _, ok in checks), [f"{'PASS' if ok else 'FAIL'}  {text}" for text, ok in checks]


def compare(old_dir, new_dir, data, output=None) -> dict:
    sets = load_sets(Path(data))
    texts = [t for s in sets.values() for t in s[0]]
    scores = {}
    for name, folder in (("old", old_dir), ("new", new_dir)):
        answers = predict(folder, texts)
        scores[name] = {s: metrics(labels, [answers[t] for t in rows]) for s, (rows, labels) in sets.items()}
    for name in sets:
        print(f"\n{name}  (n={scores['old'][name]['n']})")
        for key in list(scores["old"][name])[1:]:
            print(f"  {key:<28} {scores['old'][name][key]!s:>8} -> {scores['new'][name][key]!s:>8}")
    # The rule skips old rows we changed on purpose, so always show them all too.
    full = "test, old labels"
    print(f"\nFULL OLD-LABEL SCORE (all {scores['old'][full]['n']} rows, not used by the rule)")
    for key in ("macro F1", f"recall {DIRECT}", f"recall {INDIRECT}", "false alarms on Safe"):
        print(f"  {key:<28} {scores['old'][full][key]!s:>8} -> {scores['new'][full][key]!s:>8}")
    accepted, reasons = decide(scores["old"], scores["new"])
    print("\n" + "\n".join(reasons) + f"\n\n{'ACCEPT' if accepted else 'REJECT'} the new model")
    result = {"scores": scores, "accepted": accepted, "checks": reasons}
    if output:
        Path(output).write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("--old", "--new", "--data"):
        parser.add_argument(flag, required=True)
    parser.add_argument("--output")
    a = parser.parse_args()
    compare(a.old, a.new, a.data, a.output)
