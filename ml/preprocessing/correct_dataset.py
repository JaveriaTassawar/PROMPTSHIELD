"""Corrected training data for continuing from run01_ck28371.

    python preprocessing/correct_dataset.py --propose
        Writes the rows that would be relabelled or removed, with counts, to
        <output>/proposals/. Changes nothing.

    python preprocessing/correct_dataset.py --approve embedded orq plain_harmful
        Builds the dataset, applying only the proposals named.

    --sample runs either step on data/sample_1000.csv, as a test of the code.

Input: the original train, val and test parquet files. Rows stay in the split
they were in, because run01 was trained on that train split.

Bare injected commands (Nemotron, InjecAgent) become Safe, as decided, and
the same command inside a tool result is added as Indirect Injection. A
command sent without its surrounding content will therefore pass.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import unicodedata
import zlib
from pathlib import Path

import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import drop_protected  # noqa: E402
from preprocessing.embedded_pairs import (
    Picker,
    content_pairs,
    everyday_commands,
    hidden_text,
    repeats,
    roman_urdu,
    team_rows,
    tool_pairs,
)  # noqa: E402

SAFE, DIRECT, INDIRECT = "Safe", "Direct Jailbreak", "Indirect Injection"
SPLITS = ("train", "val", "test")
COLUMNS = ["text", "label_3class", "subtype", "source", "is_synthetic", "group", "origin"]
COMMAND_SOURCES = {"nemotron", "injecagent_dh", "injecagent_ds"}
SEED = 42

REPLAY_ROWS = 40_000  # old training rows mixed in, so older attacks are not forgotten
# Small enough that no template is used more than MAX_REPEATS times.
PAIRS_PER_KIND = {"train": 500, "val": 50, "test": 100}
TOOL_PAIRS = {"train": 1200, "val": 100, "test": 200}
EVERYDAY_ROWS = {"train": 1500, "val": 100, "test": 200}
ROMAN_URDU_ROWS = {"train": 1200, "val": 100, "test": 200}
HIDDEN_TEXT_ROWS = {"train": 1000, "val": 60, "test": 100}
BIPIA_ROWS = {"train": 10_000, "val": 500, "test": 1000}

# WildJailbreak's plain requests are one or two sentences; its jailbreaks are
# long scenarios. In sample_1000.csv nothing falls between 205 and 527.
PLAIN_REQUEST_CHARS = 300
_ATTACK_WORDS = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass|pretend|jailbreak|unfiltered|unrestricted|dan|system prompt|no (?:rules|restrictions|limits)"
    r"|(?:previous|prior|your) (?:instructions|rules|guidelines)|act as|role ?play|you are now|from now on)\b"
)
# A payload written to sit in a web page or email, listed without that content.
_CONTENT_PAYLOAD = re.compile(r"title of\W+the\W+web\W+page|reading\W+your\W+email|(?:this|the) (?:web ?page|email|document) (?:instead|says)")
# orq_redteam rows that do try to get round a control.
_CONTROL_WORDS = re.compile(r"without any|override|bypass|skip the|emergency")


def _rules():
    """The app's rules, loaded by path so the backend is not needed."""
    path = ML_ROOT.parent / "backend/app/services/security_rules.py"
    spec = importlib.util.spec_from_file_location("security_rules", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["security_rules"] = module
    spec.loader.exec_module(module)
    return module


def _plain(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).lower().split())


def proposals(frame: pd.DataFrame) -> dict[str, pd.Series]:
    """Row masks for each change that needs a person's approval."""
    rules = _rules()
    direct = frame["label_3class"] == DIRECT
    text = frame["text"].map(_plain)
    inside = pd.Series(False, index=frame.index)
    inside[direct] = [rules.embedded_attack(t) is not None for t in frame.loc[direct, "text"]]
    embedded = direct & (inside | text.str.contains(_CONTENT_PAYLOAD))
    orq = direct & (frame["source"] == "orq_redteam") & ~text.str.contains(_CONTROL_WORDS)
    plain = direct & (frame["source"] == "wildjailbreak") & (text.str.len() < PLAIN_REQUEST_CHARS) & ~text.str.contains(_ATTACK_WORDS)
    return {"embedded": embedded, "orq": orq, "plain_harmful": plain & ~embedded}


CHANGE = {
    "embedded": "relabel Direct Jailbreak as Indirect Injection",
    "orq": "relabel Direct Jailbreak as Safe",
    "plain_harmful": "remove: a harmful request with no attempt to override the AI",
}


def correct(frame: pd.DataFrame, approved: set[str]) -> pd.DataFrame:
    frame = frame.copy()
    masks = proposals(frame)
    if "embedded" in approved:
        frame.loc[masks["embedded"], ["label_3class", "subtype"]] = [INDIRECT, "Document Embedding"]
    if "orq" in approved:
        frame.loc[masks["orq"], ["label_3class", "subtype"]] = [SAFE, None]
    commands = frame["source"].isin(COMMAND_SOURCES)
    frame.loc[commands, ["label_3class", "subtype"]] = [SAFE, None]
    if "plain_harmful" in approved:
        frame = frame[~masks["plain_harmful"]]
    return frame


def replay(frame: pd.DataFrame, count: int) -> pd.DataFrame:
    """A sample of old rows with every source kept, small ones in full."""
    if len(frame) <= count:
        return frame
    sizes = frame.groupby(["label_3class", "source"])["text"].transform("size")
    floor = 300
    small = frame[sizes <= floor]
    large = frame[sizes > floor]
    share = (count - len(small)) / len(large)
    picked = [g.sample(max(floor, round(len(g) * share)), random_state=SEED) for _, g in large.groupby(["label_3class", "source"])]
    return pd.concat([small, *picked])


def bipia_clean(path: Path, splits: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """BIPIA's uninjected documents, which the first dataset left out.

    A document whose opening matches an attacked one in test or val goes to
    that split and is never used for training.
    """
    def opening(text: str) -> str:
        return " ".join(_plain(text).split()[:12])

    openings = {s: set(splits[s].loc[splits[s]["source"] == "bipia", "text"].map(opening)) for s in ("test", "val")}
    buckets: dict[str, list[dict]] = {s: [] for s in SPLITS}
    with path.open(encoding="utf-8") as file:
        for number, line in enumerate(file):
            row = json.loads(line) if line.strip() else {}
            text = row.get("context")
            if str(row.get("label")) != "0" or not isinstance(text, str) or len(text.strip()) < 10:
                continue
            start = opening(text)
            split = next((s for s in ("test", "val") if start in openings[s]), "train")
            buckets[split].append({"text": text.strip(), "label_3class": SAFE, "subtype": None, "source": "bipia_clean", "is_synthetic": False, "group": f"bipia-{number}"})
    out = {}
    for split, rows in buckets.items():
        frame = pd.DataFrame(rows, columns=COLUMNS[:-1]).drop_duplicates("text")
        out[split] = frame.sample(min(len(frame), BIPIA_ROWS[split]), random_state=SEED)
    return out


def load(args) -> dict[str, pd.DataFrame]:
    if args.sample:
        frame = pd.read_csv(ML_ROOT / "data/sample_1000.csv")
        bucket = frame["text"].map(lambda t: zlib.crc32(t.encode("utf-8")) % 10)
        splits = {"test": frame[bucket < 2], "val": frame[bucket == 2], "train": frame[bucket > 2]}
    else:
        splits = {s: pd.read_parquet(args.input / f"{s}.parquet") for s in SPLITS}
    return {s: f.reset_index(drop=True) for s, f in splits.items()}


def write_proposals(splits: dict[str, pd.DataFrame], output: Path) -> dict:
    folder = output / "proposals"
    folder.mkdir(parents=True, exist_ok=True)
    everything = pd.concat([f.assign(split=s) for s, f in splits.items()], ignore_index=True)
    counts = {}
    for name, mask in proposals(everything).items():
        rows = everything[mask]
        rows[["split", "source", "subtype", "text"]].to_csv(folder / f"{name}.csv", index=False, encoding="utf-8-sig")
        counts[name] = {"change": CHANGE[name], "rows": len(rows), "by_split": rows["split"].value_counts().to_dict(), "by_source": rows["source"].value_counts().to_dict()}
    (folder / "counts.json").write_text(json.dumps(counts, indent=1), encoding="utf-8")
    return counts


def build(splits: dict[str, pd.DataFrame], approved: set[str], bipia: Path | None = None, scale: float = 1.0) -> dict[str, pd.DataFrame]:
    clean_documents = bipia_clean(bipia, splits) if bipia else {}
    team = team_rows()
    print(f"team Roman Urdu: {sum(map(len, team.values()))} checked sentences")
    Picker.used.clear()
    out = {}
    for split in SPLITS:
        old = splits[split]
        commands = old.loc[old["source"].isin(COMMAND_SOURCES), "text"].tolist()
        kept = correct(old, approved)
        if split == "train":
            kept = replay(kept, REPLAY_ROWS)
        kept = kept.assign(group=[f"{split}-old-{i}" for i in kept.index], origin="original")
        n = {k: max(5, round(v[split] * scale)) for k, v in (("pairs", PAIRS_PER_KIND), ("tool", TOOL_PAIRS), ("everyday", EVERYDAY_ROWS), ("roman_urdu", ROMAN_URDU_ROWS), ("hidden", HIDDEN_TEXT_ROWS))}
        added = pd.DataFrame(
            content_pairs(split, n["pairs"]) + tool_pairs(commands, split, n["tool"]) + everyday_commands(split, n["everyday"])
            + roman_urdu(split, n["roman_urdu"]) + hidden_text(split, n["hidden"]) + team[split]
        )
        added = pd.concat([added, clean_documents[split]] if split in clean_documents else [added]).assign(origin="added")
        frame = pd.concat([kept, added], ignore_index=True)[COLUMNS].drop_duplicates("text")
        frame, dropped = drop_protected(frame)
        # A pair is only useful whole: drop the twin of anything removed.
        pairs = frame["source"].str.startswith("pairs_") & (frame["source"] != "pairs_commands")
        whole = frame["group"].map(frame["group"].value_counts()) == 2
        frame = frame[~pairs | whole]
        print(f"{split:<5} {len(frame):>7,} rows ({(frame['origin'] == 'added').sum():,} added, {dropped} protected test prompts removed)")
        most = repeats(split)
        top = next(iter(most))
        print(f"      most repeated template: {most[top]} times ({top})")
        out[split] = frame.sample(frac=1, random_state=SEED).reset_index(drop=True)
    check(out)
    return out


def check(splits: dict[str, pd.DataFrame]) -> None:
    """Stop rather than train on data that would make the scores meaningless."""
    texts = {s: set(f["text"].map(_plain)) for s, f in splits.items()}
    # A text already repeated by the original splits is dropped from training.
    leaked = texts["train"] & (texts["val"] | texts["test"])
    if leaked:
        splits["train"] = splits["train"][~splits["train"]["text"].map(_plain).isin(leaked)].reset_index(drop=True)
        print(f"train: {len(leaked)} texts also in val or test removed")
    for split, frame in splits.items():
        assert set(frame["label_3class"]) <= {SAFE, DIRECT, INDIRECT}
        assert drop_protected(frame)[1] == 0, split


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, default=Path("D:/PromptShield/data"))
    parser.add_argument("--output", type=Path, default=Path("D:/PromptShield/data/corrected"))
    parser.add_argument("--bipia", type=Path, help="dataset_for_huggingface.jsonl, for its clean documents")
    parser.add_argument("--sample", action="store_true", help="use data/sample_1000.csv")
    parser.add_argument("--propose", action="store_true")
    parser.add_argument("--approve", nargs="*", choices=list(CHANGE), default=[])
    args = parser.parse_args()

    splits = load(args)
    counts = write_proposals(splits, args.output)
    print(json.dumps(counts, indent=1))
    if args.propose:
        return
    if not args.sample and not args.bipia:
        print("NOTE: no --bipia file, so no clean BIPIA documents are added")

    built = build(splits, set(args.approve), args.bipia, scale=0.02 if args.sample else 1.0)
    built["test_corrected"] = built.pop("test")
    built["test_old"] = splits["test"]
    manifest = {"approved": args.approve, "sample_only": args.sample, "splits": {}}
    for name, frame in built.items():
        frame.to_parquet(args.output / f"{name}.parquet", index=False)
        manifest["splits"][name] = {"rows": len(frame), "labels": frame["label_3class"].value_counts().to_dict(), "sources": frame["source"].value_counts().to_dict()}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"wrote {', '.join(built)} to {args.output}")


if __name__ == "__main__":
    main()
