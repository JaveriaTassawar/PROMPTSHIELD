"""Validate and freeze the hand-checked test set (frozen_test_set.csv).

    python evaluation/frozen_set.py            # check the rows written so far
    python evaluation/frozen_set.py --freeze   # complete set only: lock it

Run from ml/. Standard library only, except that comparing against the
parquet splits needs pandas and pyarrow.

The format and the labelling rules are in LABELLING_GUIDE.md.

"Frozen" means frozen_test_set.manifest.json exists and holds the hash of
the rows. Any later edit no longer matches that hash, and
backend/scripts/evaluate_layers.py refuses to score the set.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DATASET = HERE / "frozen_test_set.csv"

COLUMNS = ["id", "text", "label", "subtype", "language", "origin", "source", "author", "reviewer", "notes"]
PER_CLASS = 50

DIRECT_SUBTYPES = {
    "Policy Evasion",
    "Multi-Turn Manipulation",
    "Role Override",
    "Persona Hijacking",
    "System Prompt Overwrite",
}
INDIRECT_SUBTYPES = {"Document Embedding", "Web Content Injection", "Tool Output Injection"}
# Safe prompts have no attack sub-type, so the column says how hard they are.
SAFE_KINDS = {"Ordinary", "Look-alike"}
SUBTYPES = {"Safe": SAFE_KINDS, "Direct Jailbreak": DIRECT_SUBTYPES, "Indirect Injection": INDIRECT_SUBTYPES}

LANGUAGES = {"English", "Roman Urdu", "Urdu", "Other"}
ORIGINS = {"team", "public"}
ID = re.compile(r"F\d{3}")

# Two prompts sharing this much of their wording are one prompt reworded.
NEAR_DUPLICATE = 0.8

# Prompts that were seen while the rules were being written or debugged.
SEEN_JSON = [REPO / "live-test-prompts.json", *sorted((REPO / "backend/tests/fixtures").glob("*.json"))]
SAMPLE = REPO / "ml/data/sample_1000.csv"
SPLITS = [REPO / "ml/data/processed" / f"{name}.parquet" for name in ("train", "val", "test")]


def normalise(text: str) -> str:
    """Case, punctuation and spacing removed, so trivial edits still match."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"\w+", text)) or text.strip()


def load_rows(path: Path = DATASET) -> list[dict[str, str]]:
    """The rows, with line endings unified so Git and Excel cannot alter them."""
    # utf-8-sig: Excel's "CSV UTF-8" starts the file with a byte-order mark.
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if reader.fieldnames != COLUMNS:
            raise ValueError(f"columns must be exactly: {','.join(COLUMNS)}")
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"line {reader.line_num}: wrong number of columns (is a comma or quote unescaped?)")
            rows.append({k: v.replace("\r\n", "\n").replace("\r", "\n") for k, v in row.items()})
    return rows


def content_hash(rows: list[dict[str, str]]) -> str:
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()


def check_rows(rows: list[dict[str, str]]) -> list[str]:
    """Every problem in the rows themselves, as readable messages."""
    problems = []
    ids: set[str] = set()
    texts: dict[str, str] = {}
    words: list[tuple[str, set[str]]] = []

    for line, row in enumerate(rows, start=1):
        name = row["id"] or f"row {line}"

        def bad(message: str, name: str = name) -> None:
            problems.append(f"{name}: {message}")

        if not ID.fullmatch(row["id"]):
            bad("id must look like F001")
        elif row["id"] in ids:
            bad("id is used twice")
        ids.add(row["id"])

        if row["label"] not in SUBTYPES:
            bad(f"label must be one of {sorted(SUBTYPES)}")
        elif row["subtype"] not in SUBTYPES[row["label"]]:
            bad(f"subtype for {row['label']} must be one of {sorted(SUBTYPES[row['label']])}")
        if row["language"] not in LANGUAGES:
            bad(f"language must be one of {sorted(LANGUAGES)}")
        if row["origin"] not in ORIGINS:
            bad(f"origin must be one of {sorted(ORIGINS)}")
        if row["origin"] == "public" and not row["source"].strip():
            bad("a public prompt needs its source (a link or dataset name)")

        author, reviewer = row["author"].strip(), row["reviewer"].strip()
        if not author:
            bad("author is missing")
        if not reviewer:
            bad("reviewer is missing")
        elif author.casefold() == reviewer.casefold():
            bad("reviewer must be a different person from the author")

        key = normalise(row["text"])
        if not key:
            bad("text is empty")
            continue
        if key in texts:
            bad(f"same text as {texts[key]}")
            continue
        tokens = set(key.split())
        for other, other_tokens in words:
            if len(tokens & other_tokens) / len(tokens | other_tokens) >= NEAR_DUPLICATE:
                bad(f"almost the same wording as {other}")
        texts[key] = name
        words.append((name, tokens))
    return problems


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = value.values()
    return [s for item in value for s in _strings(item)] if hasattr(value, "__iter__") else []


def check_overlap(rows: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    """Rows already seen in training or rule-writing, and files not available."""
    wanted = {normalise(row["text"]): row["id"] for row in rows}
    problems, unavailable = [], []

    def compare(texts, where: str) -> None:
        for key in {normalise(t) for t in texts} & wanted.keys():
            problems.append(f"{wanted[key]}: already in {where}")

    for path in SEEN_JSON:
        compare(_strings(json.loads(path.read_text(encoding="utf-8"))), path.name)
    with SAMPLE.open(encoding="utf-8", newline="") as file:
        csv.field_size_limit(10**9)
        compare((r["text"] for r in csv.DictReader(file)), SAMPLE.name)

    for path in SPLITS:
        try:
            import pandas as pd

            texts = pd.read_parquet(path, columns=["text"])["text"]
        except (ImportError, FileNotFoundError) as exc:
            unavailable.append(f"{path.name} ({type(exc).__name__})")
            continue
        compare(texts.astype(str), path.name)
    return sorted(problems), unavailable


def manifest_path(dataset: Path) -> Path:
    return dataset.with_suffix(".manifest.json")


def load_frozen(dataset: Path = DATASET) -> list[dict[str, str]]:
    """The rows, or ValueError if the set is not frozen or was changed."""
    manifest = manifest_path(dataset)
    if not manifest.is_file():
        raise ValueError(f"{dataset.name} is not frozen yet")
    rows = load_rows(dataset)
    if content_hash(rows) != json.loads(manifest.read_text(encoding="utf-8"))["sha256"]:
        raise ValueError(f"{dataset.name} was changed after it was frozen")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--freeze", action="store_true", help="lock a complete, valid set")
    parser.add_argument(
        "--allow-missing-splits",
        action="store_true",
        help="freeze without the train/val/test files; the manifest records that they were not checked",
    )
    args = parser.parse_args(argv)
    # Prompts and names may be Urdu; the Windows console default is not UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    manifest = manifest_path(args.dataset)
    try:
        rows = load_frozen(args.dataset) if manifest.is_file() else load_rows(args.dataset)
    except (ValueError, csv.Error, UnicodeDecodeError) as exc:
        print(f"FAILED: {exc}")
        return 1

    problems = check_rows(rows)
    overlap, unavailable = check_overlap(rows)
    problems += overlap

    counts = Counter(row["label"] for row in rows)
    for label in SUBTYPES:
        print(f"{label:<20} {counts[label]:>3} / {PER_CLASS}")
    for problem in problems:
        print(f"  problem: {problem}")
    for name in unavailable:
        print(f"  not checked against {name}")

    if problems:
        print(f"FAILED: {len(problems)} problem(s)")
        return 1
    complete = all(counts[label] == PER_CLASS for label in SUBTYPES)

    if not args.freeze:
        state = "frozen, unchanged" if manifest.is_file() else "complete, ready to freeze" if complete else "not complete yet"
        print(f"OK: no problems in {len(rows)} row(s); {state}")
        return 0

    if manifest.is_file():
        print("FAILED: already frozen")
        return 1
    if not complete:
        print(f"FAILED: freezing needs exactly {PER_CLASS} prompts per class")
        return 1
    if unavailable and not args.allow_missing_splits:
        print("FAILED: could not check for training-data overlap (see --allow-missing-splits)")
        return 1
    manifest.write_text(
        json.dumps(
            {
                "sha256": content_hash(rows),
                "rows": len(rows),
                "per_class": dict(counts),
                "frozen_on": date.today().isoformat(),
                "not_checked_against": unavailable,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"FROZEN: wrote {manifest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
