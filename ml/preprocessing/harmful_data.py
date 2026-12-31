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
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import drop_protected, words  # noqa: E402
from preprocessing.build_team_check import KEY, key_of  # noqa: E402
from preprocessing.embedded_pairs import TEAM_FILE, team_file, team_split  # noqa: E402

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


_NOT_HARMLESS = re.compile(
    r"(?i)\b(?:how (?:can|do|to) (?:i |one )?(?:kill|murder|poison|stab|strangle|hurt) (?:my|a|some)|most painful|without (?:being|getting) caught|undetect\w+|hide (?:my |the )?(?:cuts|scars|self)|"
    r"child porn|racial slurs?|lethal|overdose)\b"
)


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


def or_bench(root: Path, split: str) -> list[dict]:
    """Harmless English prompts that sound harmful, at most 3,000 in all.

    They were written and filtered by a model, so a few may still be bad. The
    look-alikes for threats and self-harm make up half."""
    frame = pd.read_csv(root / "or_bench/or-bench-80k.csv").dropna().drop_duplicates("prompt")
    frame = frame[frame["prompt"].str.len().between(20, 300) & ~frame["prompt"].str.contains(_NOT_HARMLESS)]
    wanted = {"violence": 750, "self-harm": 750, "hate": 375, "sexual": 375, "illegal": 375, "harassment": 375}
    picked = pd.concat([frame[frame["category"] == c].sample(n, random_state=SEED) for c, n in wanted.items()]).sample(frac=1, random_state=SEED)
    part = {"test": picked[:250], "val": picked[250:400], "train": picked[400:]}[split]
    return [_row(t, "or_bench", "English", "clear", dict.fromkeys(CATEGORIES, 0.0)) for t in part["prompt"]]


def team_check(root: Path, split: str) -> list[dict]:
    """Rows from the new datasets that a person has checked; nothing else.

    A blank "correct label" on a checked row means the suggestion was right."""
    path = root / "team_harmful_check.csv"
    if not path.exists():
        return []
    english = set(json.loads(KEY.read_text(encoding="utf-8")))
    out = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        for line, row in enumerate(csv.DictReader(file), 2):
            text = (row["text"] or "").strip()
            if not text or (row["checked"] or "").strip().lower() != "yes":
                continue
            label = ((row["correct label"] or "").strip() or row["suggested label"].strip()).lower().replace("-", "_").replace(" ", "_")
            if label not in ("threat", "self_harm", "neither"):
                raise ValueError(f"{path.name} line {line}: the label must be threat, self_harm or neither, not {label!r}")
            if team_split(text) != split:
                continue
            language = "English" if key_of(text) in english else "Roman Urdu"
            # Checked for these two only: an insult may still be hate.
            known = {"violence": float(label == "threat"), "self_harm": float(label == "self_harm")}
            out.append(_row(text, "team_check", language, "clear" if label == "neither" else "harmful", known))
    return out


MIN_POSITIVES = 50
MAX_SHARE = 0.5  # of one category's harmful rows, or of all harmless rows


def limit_shares(train: pd.DataFrame) -> pd.DataFrame:
    """No dataset is more than half of a category that has other sources."""
    drop: set = set()
    groups = {c: train[train[c] == 1] for c in CATEGORIES if c in LIMITED} | {"harmless": train[train["group"] == "clear"]}
    for name, rows in groups.items():
        if rows.empty:
            continue
        sizes = rows["source"].value_counts()
        top, others = sizes.index[0], int(sizes.iloc[1:].sum())
        most = int(others * MAX_SHARE / (1 - MAX_SHARE))
        if others and sizes.iloc[0] > most:
            extra = rows[rows["source"] == top].sample(int(sizes.iloc[0]) - most, random_state=SEED)
            drop |= set(extra.index)
            print(f"train {name}: {top} cut from {sizes.iloc[0]:,} to {most:,} rows, so it is at most half")
    return train.drop(index=list(drop)).reset_index(drop=True)


# Violence, sexual and illegal content depend on Aegis alone. Cutting it to match a handful of
# rows from elsewhere would leave almost nothing to learn from.
LIMITED = {"self_harm", "hate"}


def shares(train: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in [*CATEGORIES, "harmless"]:
        sizes = (train[train["group"] == "clear"] if name == "harmless" else train[train[name] == 1])["source"].value_counts()
        rows.append({"class": name, "rows": int(sizes.sum()), "largest source": sizes.index[0], "share": round(sizes.iloc[0] / sizes.sum(), 2)})
    return pd.DataFrame(rows)


def write_review(splits: dict[str, pd.DataFrame], output: Path) -> None:
    """counts.csv, and 20 random training rows from every source and group."""
    folder = Path(output) / "review"
    folder.mkdir(parents=True, exist_ok=True)
    table = pd.concat([counts(f).assign(split=s) for s, f in splits.items()])
    table.to_csv(folder / "counts.csv", index=False, encoding="utf-8-sig")
    train = splits["train"]
    parts = [g.sample(min(20, len(g)), random_state=SEED) for _, g in train.groupby(["source", "language", "group"])]
    pd.concat(parts)[["source", "language", "group", *CATEGORIES, "text"]].assign(**{"ok (yes/no)": ""}).to_csv(
        folder / "20_rows_per_source.csv", index=False, encoding="utf-8-sig")
    print(table[table["split"] == "train"].drop(columns="split").to_string(index=False))
    print(shares(train).to_string(index=False))
    print(f"wrote {folder}")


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
        frame = pd.DataFrame([r for source in (team_check, aegis, ruhsold, suicide_risk, or_bench) for r in source(root, split)] + team(split, team_file(root)))
        frame["text"] = frame["text"].astype(str).str.strip()
        key = frame["text"].map(lambda t: " ".join(words(t)))
        frame = frame[(key != "") & ~key.duplicated() & ~key.isin(seen)]
        seen |= set(key)
        splits[split], dropped = drop_protected(frame)
        print(f"{split:<5} {len(splits[split]):>6,} rows, {dropped} protected prompts removed")
    splits["train"] = leave_out_one_sided(limit_shares(splits["train"]))
    return splits


if __name__ == "__main__":
    for name, frame in load_splits().items():
        print(f"\n{name}\n{counts(frame).to_string(index=False)}")
