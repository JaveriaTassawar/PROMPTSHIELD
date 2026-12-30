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

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import drop_protected, words  # noqa: E402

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


def load_splits(root: Path = DATA) -> dict[str, pd.DataFrame]:
    """train, val and test with no shared text and no protected test prompt."""
    seen: set[str] = set()
    splits = {}
    for split in ("test", "val", "train"):  # test keeps a text that appears twice
        frame = pd.DataFrame([r for source in (aegis, ruhsold, suicide_risk) for r in source(root, split)])
        frame["text"] = frame["text"].astype(str).str.strip()
        key = frame["text"].map(lambda t: " ".join(words(t)))
        frame = frame[(key != "") & ~key.duplicated() & ~key.isin(seen)]
        seen |= set(key)
        splits[split], dropped = drop_protected(frame)
        print(f"{split:<5} {len(splits[split]):>6,} rows, {dropped} protected prompts removed")
    return splits
