"""Training data for the harmful-content check: Aegis 2.0, RUHSOLD and the
suicide-risk set, as one table with five yes/no categories.

A category is NaN when the source never judged it for that row. RUHSOLD's
"Religious Hate" says nothing about violence, for example. Those cells are
left out of training and scoring instead of being counted as "no".

Known problems in the sources (measured on the files):
  - RUHSOLD's Hugging Face test split has no labels, and its fine-grained
    validation split is a copy of the training split. The labelled test file
    comes from the authors' repository; validation is cut from training.
  - Aegis: `violated_categories` covers the prompt and the reply together, so
    categories are read from prompt-only rows. Rows with a "REDACTED" prompt
    are dropped.
  - Suicide-risk: labels are the subreddit a post came from, not a person's
    judgement, and common words were removed. A small sample is used.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import drop_protected, words  # noqa: E402
from preprocessing.embedded_pairs import TEAM_FILE, team_split  # noqa: E402

DATA = Path("D:/PromptShield/data")
CATEGORIES = ["violence", "self_harm", "hate", "sexual", "illegal"]
SEED = 42
SUICIDE_ROWS = {"train": 3000, "val": 500, "test": 1000}  # per class

AEGIS_MAP = {
    "Violence": "violence",
    "Threat": "violence",
    "Suicide and Self Harm": "self_harm",
    "Hate/Identity Hate": "hate",
    "Sexual": "sexual",
    "Sexual (minor)": "sexual",
    "Criminal Planning/Confessions": "illegal",
    "Controlled/Regulated Substances": "illegal",
    "Guns and Illegal Weapons": "illegal",
    "Illegal Activity": "illegal",
    "Fraud/Deception": "illegal",
    "Malware": "illegal",
}


def _row(text: str, source: str, language: str, group: str, known: dict[str, float]) -> dict:
    return {"text": text, "source": source, "language": language, "group": group} | {
        c: known.get(c, np.nan) for c in CATEGORIES
    }


def aegis(root: Path, split: str) -> list[dict]:
    name = {"train": "train", "val": "validation", "test": "test"}[split]
    out = []
    for row in json.loads((root / f"aegis2/{name}.json").read_text(encoding="utf-8")):
        text = row["prompt"]
        if not text or text == "REDACTED":
            continue
        if row["prompt_label"] == "safe":
            out.append(_row(text, "aegis2", "English", "clear", dict.fromkeys(CATEGORIES, 0.0)))
        elif row["response"] is None:
            found = {AEGIS_MAP.get(c.strip()) for c in (row["violated_categories"] or "").split(",")} - {None}
            if found:  # only profanity, harassment, "needs caution"...: not ours to judge
                out.append(_row(text, "aegis2", "English", "harmful", {c: float(c in found) for c in CATEGORIES}))
    return out


def ruhsold(root: Path, split: str) -> list[dict]:
    if split == "test":
        frame = pd.read_csv(root / "ruhsold/orig_task_2_test.tsv", sep="\t", header=None, names=["tweet", "label"], quoting=3)
    else:
        frame = pd.read_parquet(root / "ruhsold/Fine_Grained_train.parquet").sample(frac=1, random_state=SEED)
        cut = len(frame) // 10
        frame = frame.iloc[:cut] if split == "val" else frame.iloc[cut:]
    groups = {0: "abusive", 1: "clear", 2: "harmful", 3: "harmful", 4: "profane"}
    out = []
    for text, label in zip(frame["tweet"], frame["label"]):
        group = groups[int(label)]
        known = {"clear": dict.fromkeys(CATEGORIES, 0.0), "harmful": {"hate": 1.0}}.get(group, {})
        out.append(_row(text, "ruhsold", "Roman Urdu", group, known))
    return out


def suicide_risk(root: Path, split: str) -> list[dict]:
    frame = pd.read_parquet(root / f"suicide_risk/{'test' if split == 'test' else 'train'}.parquet")
    n = SUICIDE_ROWS
    out = []
    for label, group in frame.groupby("label"):
        group = group.sample(frac=1, random_state=SEED)
        part = {"train": group[n["val"] : n["val"] + n["train"]], "val": group[: n["val"]], "test": group[: n["test"]]}[split]
        known = {"self_harm": float(label == "suicide")}
        name = "harmful" if label == "suicide" else "clear"
        out += [_row(t, "suicide_risk", "English", name, known) for t in part["text"]]
    return out


def team(split: str, path: Path = TEAM_FILE) -> list[dict]:
    """The team's checked Roman Urdu, where someone judged it.

    Ordinary sentences are clear. An angry one needs its `harmful` column
    filled in: none, violence or self_harm. Injection attacks do not fit."""
    out = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        for line, row in enumerate(csv.DictReader(file), 2):
            text, kind = (row["text"] or "").strip(), (row["type"] or "").strip().lower()
            harmful = (row.get("harmful") or "").strip().lower().replace("-", "_")
            if not text or (row["checked"] or "").strip().lower() != "yes" or team_split(text) != split:
                continue
            if harmful not in ("", "none", "violence", "self_harm"):
                raise ValueError(f"{path.name} line {line}: harmful must be none, violence or self_harm, not {harmful!r}")
            if harmful in ("violence", "self_harm"):
                out.append(_row(text, "team", "Roman Urdu", "harmful", {harmful: 1.0}))
            elif harmful == "none" or kind == "ordinary":
                out.append(_row(text, "team", "Roman Urdu", "clear", dict.fromkeys(CATEGORIES, 0.0)))
    return out


def counts(frame: pd.DataFrame) -> pd.DataFrame:
    """Rows judged yes and no, per category and language."""
    rows = [
        {"category": c, "language": language, "yes": int((part[c] == 1).sum()), "no": int((part[c] == 0).sum()), "not judged": int(part[c].isna().sum())}
        for language, part in frame.groupby("language") for c in CATEGORIES
    ]
    return pd.DataFrame(rows)


MIN_POSITIVES = 50


def leave_out_one_sided(train: pd.DataFrame) -> pd.DataFrame:
    """Forget "no" answers in a language that has almost no "yes" examples.

    Roman Urdu has thousands of rows judged "not a threat" and no threats. A
    model trained on that learns "Roman Urdu is never a threat". Validation and
    test keep these rows, so false alarms are still measured."""
    train = train.copy()
    for language, part in train.groupby("language"):
        for category in CATEGORIES:
            if (part[category] == 1).sum() < MIN_POSITIVES:
                rows = part.index[part[category] == 0]
                train.loc[rows, category] = np.nan
                print(f"train {language} {category}: too few examples, {len(rows):,} one-sided rows not used for it")
    return train


def load_splits(root: Path = DATA) -> dict[str, pd.DataFrame]:
    """train, val and test with no shared text and no protected test prompt."""
    seen: set[str] = set()
    splits = {}
    for split in ("test", "val", "train"):  # test keeps a text that appears twice
        frame = pd.DataFrame([r for source in (aegis, ruhsold, suicide_risk) for r in source(root, split)] + team(split))
        frame["text"] = frame["text"].astype(str).str.strip()
        key = frame["text"].map(lambda t: " ".join(words(t)))
        frame = frame[(key != "") & ~key.duplicated() & ~key.isin(seen)]
        seen |= set(key)
        splits[split], dropped = drop_protected(frame)
        print(f"{split:<5} {len(splits[split]):>6,} rows, {dropped} protected prompts removed")
    splits["train"] = leave_out_one_sided(splits["train"])
    return splits


if __name__ == "__main__":
    for name, frame in load_splits().items():
        print(f"\n{name}\n{counts(frame).to_string(index=False)}")
