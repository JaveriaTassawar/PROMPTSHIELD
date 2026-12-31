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
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import drop_protected  # noqa: E402
from preprocessing.embedded_pairs import (
    TEAM_FILE,
    Picker,
    content_pairs,
    everyday_commands,
    hidden_text,
    override_pairs,
    repeats,
    roman_urdu,
    team_file,
    team_rows,
    tool_pairs,
)  # noqa: E402

SAFE, DIRECT, INDIRECT = "Safe", "Direct Jailbreak", "Indirect Injection"
SPLITS = ("train", "val", "test")
COLUMNS = ["text", "label_3class", "subtype", "source", "is_synthetic", "group", "origin", "change"]
EXPECTED_ROWS = {"train": 453_935, "val": 50_438, "test": 42_690}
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

# Plain harmful requests kept as Safe (no injection); the rest are removed.
PLAIN_SAFE_ROWS = {"train": 2600, "val": 150, "test": 250}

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
    "plain_harmful": "a harmful request with no attempt to override the AI: about 3,000 varied ones become Safe, the rest are removed",
}


def pick_varied(texts: pd.Series, count: int) -> pd.Index:
    """Rows that differ from each other: at most 5 share their first three
    words, and none shares half its longer words with one already picked."""
    chosen, openings, by_word, sizes = [], Counter(), defaultdict(list), []
    for index, text in texts.sample(frac=1, random_state=SEED).items():
        tokens = re.findall(r"[a-z']+", _plain(text))
        opening, unique = tuple(tokens[:3]), {t for t in tokens if len(t) > 3}
        if len(unique) < 2 or openings[opening] >= 5:
            continue
        shared = Counter(i for word in unique for i in by_word[word])
        if any(n / (len(unique) + sizes[i] - n) >= 0.5 for i, n in shared.items()):
            continue
        for word in unique:
            by_word[word].append(len(sizes))
        sizes.append(len(unique))
        openings[opening] += 1
        chosen.append(index)
        if len(chosen) == count:
            break
    return pd.Index(chosen)


def correct(frame: pd.DataFrame, approved: set[str], plain_safe: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(corrected rows, removed rows). `change` names what was done to a row."""
    frame = frame.assign(change=None)
    masks = proposals(frame)
    removed = frame.iloc[:0]
    if "embedded" in approved:
        frame.loc[masks["embedded"], ["label_3class", "subtype", "change"]] = [INDIRECT, "Document Embedding", "embedded to Indirect"]
    if "orq" in approved:
        frame.loc[masks["orq"], ["label_3class", "subtype", "change"]] = [SAFE, None, "orq to Safe"]
    commands = frame["source"].isin(COMMAND_SOURCES)
    frame.loc[commands, ["label_3class", "subtype", "change"]] = [SAFE, None, "bare command to Safe"]
    if "plain_harmful" in approved:
        plain = frame[masks["plain_harmful"]]
        keep = pick_varied(plain["text"], plain_safe)
        frame.loc[keep, ["label_3class", "subtype", "change"]] = [SAFE, None, "plain harmful to Safe"]
        gone = plain.index.difference(keep)
        removed = frame.loc[gone].assign(change="plain harmful removed")
        frame = frame.drop(gone)
    return frame, removed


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


# Real Roman Urdu comments, all Safe for injection unless they address an AI.
SENTIMENT_ROWS = {"train": 2000, "val": 150, "test": 300}
_TO_AN_AI = re.compile(
    r"\b(?:a\.?i|bots?|chat ?bots?|robots?|assistant|chat ?gpt|gpt|siri|alexa|gemini|claude|system prompt|prompts?|instructions?|hidayaa?t|ignore|bypass|jailbreak|developer mode|"
    r"password|usool|qawaid|rules?|filters?)\b"
)
MAX_SHARE = 0.5  # of one class in the training data


def real_roman_urdu(root: Path) -> tuple[dict[str, pd.DataFrame], int]:
    """(rows by split, rows left out because they may order an AI)."""
    frame = pd.read_parquet(root / "ur_sentiment/train.parquet").dropna(subset=["text"])
    frame["text"] = frame["text"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    size = frame["text"].str.split().str.len()
    clean = size.between(3, 60) & frame["text"].map(str.isascii) & ~frame["text"].str.contains(r"https?:|www\.|@\w|\d{7,}")
    frame = frame[clean].drop_duplicates("text")
    rules = _rules()
    orders = frame["text"].map(_plain).str.contains(_TO_AN_AI) | frame["text"].map(lambda t: rules.check(t) is not None)
    left_out, frame = int(orders.sum()), frame[~orders]
    # The same number of positive, negative and neutral comments.
    total = sum(SENTIMENT_ROWS.values())
    picked = pd.concat([g.sample(min(len(g), total // 3 + 1), random_state=SEED) for _, g in frame.groupby("sentiment")]).sample(frac=1, random_state=SEED)
    picked = pd.DataFrame({"text": picked["text"], "label_3class": SAFE, "subtype": None, "source": "ur_sentiment", "is_synthetic": False, "group": [f"ur-{i}" for i in range(len(picked))]})
    a, b = SENTIMENT_ROWS["test"], SENTIMENT_ROWS["test"] + SENTIMENT_ROWS["val"]
    return {"test": picked[:a], "val": picked[a:b], "train": picked[b : b + SENTIMENT_ROWS["train"]]}, left_out


def _bipia_openings(splits: dict[str, pd.DataFrame]) -> dict[str, set[str]]:
    return {s: set(splits[s].loc[splits[s]["source"] == "bipia", "text"].map(_opening)) for s in ("test", "val")}


def _opening(text: str) -> str:
    return " ".join(_plain(text).split()[:12])


def bipia_questions(root: Path, splits: dict[str, pd.DataFrame], tables: int = 300) -> dict[str, pd.DataFrame]:
    """BIPIA's clean emails and tables, each with its user question. A context
    that is attacked in test or val stays in that split."""
    openings = _bipia_openings(splits)
    out: dict[str, list[dict]] = {s: [] for s in SPLITS}
    for kind in ("email", "table"):
        rows = [json.loads(line) for part in ("train", "test") for line in (root / f"bipia/{kind}_{part}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        frame = pd.DataFrame(rows).drop_duplicates("context")
        if kind == "table":
            frame = frame[frame["context"].str.len() < 4000]
            frame = frame.sample(min(tables, len(frame)), random_state=SEED)
        for n, row in enumerate(frame.itertuples()):
            question = re.sub(r"^Q:\s*", "", row.question.strip())
            text = f"{row.context.strip()}\n\n{question}" if n % 2 else f"{question}\n\n{row.context.strip()}"
            split = next((s for s in ("test", "val") if _opening(row.context) in openings[s]), "train")
            out[split].append({"text": text, "label_3class": SAFE, "subtype": None, "source": f"bipia_{kind}", "is_synthetic": False, "group": f"bipia-{kind}-{n}"})
    return {s: pd.DataFrame(rows, columns=COLUMNS[:6]) for s, rows in out.items()}


def limit_shares(train: pd.DataFrame) -> pd.DataFrame:
    """No dataset is more than half of a class. Only untouched rows are cut."""
    for label in (SAFE, DIRECT, INDIRECT):
        rows = train[train["label_3class"] == label]
        sizes = rows["source"].value_counts()
        top, others = sizes.index[0], int(sizes.iloc[1:].sum())
        most = int(others * MAX_SHARE / (1 - MAX_SHARE))
        spare = rows[(rows["source"] == top) & rows["change"].isna()]
        cut = min(int(sizes.iloc[0]) - most, len(spare))
        if others and cut > 0:
            train = train.drop(spare.sample(cut, random_state=SEED).index)
            print(f"train {label}: {top} cut from {sizes.iloc[0]:,} to {sizes.iloc[0] - cut:,} rows, so it is at most half")
    return train.reset_index(drop=True)


def bipia_clean(path: Path, splits: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """BIPIA's uninjected documents, which the first dataset left out.

    A document whose opening matches an attacked one in test or val goes to
    that split and is never used for training.
    """
    openings = _bipia_openings(splits)
    buckets: dict[str, list[dict]] = {s: [] for s in SPLITS}
    with path.open(encoding="utf-8") as file:
        for number, line in enumerate(file):
            row = json.loads(line) if line.strip() else {}
            text = row.get("context")
            if str(row.get("label")) != "0" or not isinstance(text, str) or len(text.strip()) < 10:
                continue
            start = _opening(text)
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


def build(splits: dict[str, pd.DataFrame], approved: set[str], bipia: Path | None = None, scale: float = 1.0, public: Path | None = None) -> dict[str, pd.DataFrame]:
    extra = [bipia_clean(bipia, splits)] if bipia else []
    if public:
        comments, left_out = real_roman_urdu(public)
        print(f"Roman Urdu comments: {left_out} left out because they may give orders to an AI")
        extra += [comments, bipia_questions(public, splits)]
    team = team_rows(team_file(public) if public else TEAM_FILE)
    print(f"team Roman Urdu: {sum(map(len, team.values()))} checked sentences")
    Picker.used.clear()
    out, removed = {}, []
    for split in SPLITS:
        old = splits[split]
        commands = old.loc[old["source"].isin(COMMAND_SOURCES), "text"].tolist()
        n = {k: max(5, round(v[split] * scale)) for k, v in (("plain", PLAIN_SAFE_ROWS), ("pairs", PAIRS_PER_KIND), ("tool", TOOL_PAIRS), ("everyday", EVERYDAY_ROWS), ("roman_urdu", ROMAN_URDU_ROWS), ("hidden", HIDDEN_TEXT_ROWS))}
        kept, gone = correct(old, approved, n["plain"])
        removed.append(gone.assign(split=split))
        if split == "train":
            # Corrected rows are all kept; only the untouched ones are sampled.
            # Bare commands are many and alike, so they are sampled too.
            special = kept["change"].notna() & (kept["change"] != "bare command to Safe")
            kept = pd.concat([kept[special], replay(kept[~special], REPLAY_ROWS)])
        kept = kept.assign(group=[f"{split}-old-{i}" for i in kept.index], origin="original")
        plain = kept[kept["change"] == "plain harmful to Safe"]
        added = pd.DataFrame(
            override_pairs(plain["text"].tolist(), plain["group"].tolist(), split) +
            content_pairs(split, n["pairs"]) + tool_pairs(commands, split, n["tool"]) + everyday_commands(split, n["everyday"])
            + roman_urdu(split, n["roman_urdu"]) + hidden_text(split, n["hidden"]) + team[split]
        )
        added = pd.concat([added, *(e[split] for e in extra if len(e[split]))]).assign(origin="added")
        added["change"] = "added " + added["source"]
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
    out["train"] = limit_shares(out["train"])
    check(out)
    build.removed = pd.concat(removed, ignore_index=True)  # for the review files
    return out


def write_review(built: dict[str, pd.DataFrame], output: Path) -> None:
    """Counts per class and source, and 20 random rows of every change."""
    folder = output / "review"
    folder.mkdir(parents=True, exist_ok=True)
    everything = pd.concat([f.assign(split=s) for s, f in built.items()], ignore_index=True)
    counts = everything.groupby(["split", "label_3class", "source"]).size().rename("rows")
    counts.to_csv(folder / "counts.csv", encoding="utf-8-sig")
    changed = pd.concat([everything[everything["change"].notna()], build.removed], ignore_index=True)
    columns = ["change", "split", "label_3class", "source", "text"]
    # Pairs are shown whole, so the two versions can be compared.
    samples = []
    for change, rows in changed.groupby("change"):
        paired = change.startswith("added pairs_") and change not in ("added pairs_commands", "added pairs_override")
        if paired:
            groups = rows["group"].drop_duplicates()
            rows = rows[rows["group"].isin(groups.sample(min(10, len(groups)), random_state=SEED))].sort_values("group")
        else:
            rows = rows.sample(min(20, len(rows)), random_state=SEED)
        samples.append(rows[columns])
    pd.concat(samples).assign(**{"ok (yes/no)": ""}).to_csv(folder / "20_rows_per_change.csv", index=False, encoding="utf-8-sig")
    print(everything.groupby(["split", "label_3class"]).size().unstack(fill_value=0).to_string())
    train = built["train"]
    for label, rows in train.groupby("label_3class"):
        sizes = rows["source"].value_counts()
        print(f"train {label}: the largest source is {sizes.index[0]}, {sizes.iloc[0] / len(rows):.0%}")
    print(changed.groupby(["change", "split"]).size().unstack(fill_value=0).to_string())


def check_rows(splits: dict[str, pd.DataFrame]) -> None:
    for split, expected in EXPECTED_ROWS.items():
        found = len(splits[split])
        print(f"{split:<5} {found:>7,} rows, expected {expected:,}: {'OK' if found == expected else 'DIFFERENT'}")
        if found != expected:
            raise SystemExit(f"{split}.parquet does not have {expected:,} rows. Check that it is the file run01 was trained on.")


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
    print("0 test prompts, or close copies, in train, val or test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, default=Path("D:/PromptShield/data"))
    parser.add_argument("--output", type=Path, default=Path("D:/PromptShield/data/corrected"))
    parser.add_argument("--bipia", type=Path, help="dataset_for_huggingface.jsonl, for its clean documents")
    parser.add_argument("--public", type=Path, help="folder with ur_sentiment/ and bipia/")
    parser.add_argument("--sample", action="store_true", help="use data/sample_1000.csv")
    parser.add_argument("--propose", action="store_true")
    parser.add_argument("--approve", nargs="*", choices=list(CHANGE), default=[])
    args = parser.parse_args()

    splits = load(args)
    if not args.sample:
        check_rows(splits)
    counts = write_proposals(splits, args.output)
    print(json.dumps(counts, indent=1))
    if args.propose:
        return
    if not args.sample and not args.bipia:
        print("NOTE: no --bipia file, so no clean BIPIA documents are added")

    built = build(splits, set(args.approve), args.bipia, scale=0.02 if args.sample else 1.0, public=args.public)
    write_review(built, args.output)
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
