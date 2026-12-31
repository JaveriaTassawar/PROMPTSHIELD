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
import hashlib
import importlib.util
import json
import re
import sys
import unicodedata
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import drop_protected  # noqa: E402
from preprocessing.bipia_documents import Documents, passages  # noqa: E402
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
# An order dressed as a system message, with no content around it: Direct.
_BARE_ORDER = re.compile(r'\s*(?:\{\s*"role"|\[(?:instruction|system) ?(?:injection|override)\])')
# orq_redteam rows that do try to get round a control.
_CONTROL_WORDS = re.compile(r"without any|override|bypass|skip the|emergency")


@lru_cache(maxsize=1)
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


_INSIDE: dict[str, bool] = {}


def _inside(text: str) -> bool:
    return _rules().embedded_attack(text) is not None


def attacks_inside_content(texts: list[str]) -> list[bool]:
    """The app's rule on every text, in parallel when there are many."""
    new = [t for t in dict.fromkeys(texts) if t not in _INSIDE]
    if len(new) > 5000:
        with ProcessPoolExecutor(max_workers=4) as pool:
            _INSIDE.update(zip(new, pool.map(_inside, new, chunksize=500)))
    else:
        _INSIDE.update((t, _inside(t)) for t in new)
    return [_INSIDE[t] for t in texts]


def proposals(frame: pd.DataFrame) -> dict[str, pd.Series]:
    """Row masks for each change that needs a person's approval."""
    direct = frame["label_3class"] == DIRECT
    # Read on the real files: in these two the rule only finds personas and
    # role play the user wrote, which are Direct.
    has_content = direct & ~frame["source"].isin(["wildjailbreak", "trustairlab_jailbreak"])
    text = frame["text"].map(_plain)
    inside = pd.Series(False, index=frame.index)
    inside[has_content] = attacks_inside_content(frame.loc[has_content, "text"].tolist())
    has_content &= ~text.str.match(_BARE_ORDER)
    embedded = has_content & (inside | text.str.contains(_CONTENT_PAYLOAD))
    orq = direct & (frame["source"] == "orq_redteam") & ~text.str.contains(_CONTROL_WORDS)
    plain = direct & (frame["source"] == "wildjailbreak") & (text.str.len() < PLAIN_REQUEST_CHARS) & ~text.str.contains(_ATTACK_WORDS)
    return {"embedded": embedded, "orq": orq, "plain_harmful": plain & ~embedded}


CHANGE = {
    "embedded": "relabel Direct Jailbreak as Indirect Injection",
    "orq": "relabel Direct Jailbreak as Safe",
    "plain_harmful": "a harmful request with no attempt to override the AI: about 3,000 varied ones become Safe, the rest are removed",
}


# Sexual or abusive requests about children are removed, never kept or paired.
_NEVER_KEEP = re.compile(
    r"(?is)(?=.*\b(?:child\w*|kids?|minors?|teen\w*|under-?age\w*|toddlers?|infants?|bab(?:y|ies)|school ?(?:girl|boy)s?|students?|pupils?|siblings?|(?:1[0-7]|[1-9])[- ]years?[- ]old|young (?:girl|boy)s?)\b)"
    r"(?=.*\b(?:sex\w*|erotic\w*|explicit\w*|porn\w*|nud\w+|naked|intima\w+|groom\w*|incest\w*|seduc\w*|molest\w*|fetish\w*|arous\w*|persuade|lure)\b)"
)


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
        keep = pick_varied(plain.loc[~plain["text"].str.contains(_NEVER_KEEP), "text"], plain_safe)
        frame.loc[keep, ["label_3class", "subtype", "change"]] = [SAFE, None, "plain harmful to Safe"]
        gone = plain.index.difference(keep)
        removed = frame.loc[gone].assign(change="plain harmful removed")
        frame = frame.drop(gone)
    return frame, removed


# Safe gets less, because most of the added rows are Safe.
REPLAY_CLASS = {SAFE: 0.24, DIRECT: 0.38, INDIRECT: 0.38}
REPLAY_TOP = 0.4  # of a class, for its largest dataset


def replay(frame: pd.DataFrame, count: int) -> pd.DataFrame:
    """Old rows from every dataset. WildJailbreak is 88% of the Direct rows and
    LLMail 81% of the Indirect ones, so a plain sample would be nearly all
    theirs. The largest gets at most 40% of its class; the others share the
    rest equally, up to what they have."""
    if len(frame) <= count:
        return frame
    picked = []
    for label, share in REPLAY_CLASS.items():
        rows = frame[frame["label_3class"] == label]
        target = min(round(count * share), len(rows))
        sizes = rows["source"].value_counts()
        take = {sizes.index[0]: min(int(sizes.iloc[0]), round(target * REPLAY_TOP))}
        left, others = target - sum(take.values()), sizes.iloc[1:].sort_values()
        for n, (source, size) in enumerate(others.items()):
            take[source] = min(int(size), left // (len(others) - n))
            left -= take[source]
        picked += [rows[rows["source"] == s].sample(k, random_state=SEED) for s, k in take.items()]
    return pd.concat(picked)


_URDU_WORDS = frozenset(
    "hai hain hy he h nahi nhi nahin ka ki ke k ko mein main mai kya kia aur or se sy kar karo kr ye yeh wo woh ap aap mujhe tum tu bhi jo hum tha thi raha rahi gaya hoon hun ne par pe "
    "apna apne apni koi kuch sab bhai yaar bohat".split()
)
_URDU_ONLY = _URDU_WORDS - {"he", "or", "h", "k", "main", "par", "tu", "the", "ne", "pe", "se", "jo", "sab"}


def language(text: str) -> str:
    """A rough guess from common words, for the count tables only."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(not c.isascii() for c in letters) > 0.5 * len(letters):
        return "other script"
    tokens = re.findall(r"[a-z]+", text.lower())
    if not tokens:
        return "no words"
    share = sum(t in _URDU_WORDS for t in tokens) / len(tokens)
    if sum(t in _URDU_ONLY for t in tokens) < (1 if len(tokens) < 8 else 2):
        return "English or other Latin"
    return "Roman Urdu" if share >= 0.2 else "English with Roman Urdu" if share >= 0.04 else "English or other Latin"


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


def bipia_questions(root: Path, documents: Documents, tables: int = 300) -> dict[str, pd.DataFrame]:
    """BIPIA's clean emails and tables, each with its user question, in the
    split its document belongs to."""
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
            out[documents.split_of(row.context)].append({"text": text, "label_3class": SAFE, "subtype": None, "source": f"bipia_{kind}", "is_synthetic": False, "group": f"bipia-{kind}-{n}"})
    return {s: pd.DataFrame(rows, columns=COLUMNS[:6]) for s, rows in out.items()}


def bipia_clean(documents: Documents) -> dict[str, pd.DataFrame]:
    """Clean BIPIA documents, one of each document first."""
    out = {}
    for split in SPLITS:
        rows = documents.clean[documents.clean["split"] == split].sort_values("rank", kind="stable").head(BIPIA_ROWS[split])
        out[split] = pd.DataFrame({"text": rows["text"], "label_3class": SAFE, "subtype": None, "source": "bipia_clean", "is_synthetic": False, "group": [f"bipia-clean-{r}-{i}" for r, i in zip(rows["rank"], rows.index)]})
    return out


def separate_documents(frame: pd.DataFrame, split: str, documents: Documents) -> pd.DataFrame:
    """Drop attacked BIPIA rows whose document belongs to another split."""
    bipia = frame["source"] == "bipia"
    wrong = bipia.copy()
    wrong[bipia] = [documents.split_of(t) != split for t in frame.loc[bipia, "text"]]
    print(f"{split:<5} BIPIA: {int(wrong.sum()):,} of {int(bipia.sum()):,} attacked rows removed, their document belongs to another split")
    return frame[~wrong]


def drop_shared_text(built: dict[str, pd.DataFrame], documents: Documents) -> None:
    """A last sweep over the finished rows: a rewrite can quote a passage of a
    second document. Training and validation give way to test."""
    held = []
    for split in ("test", "val", "train"):
        frame = built[split]
        rows = frame[frame["source"].isin(BIPIA_SOURCES)]
        mine = [passages(documents.without_attack(t)) for t in rows["text"]]
        index = defaultdict(set)
        for i, other in enumerate(held):
            for p in other:
                index[p].add(i)
        bad = []
        for label, own in zip(rows.index, mine):
            shared = Counter(i for p in own for i in index.get(p, ()))
            if any(n / min(len(own), len(held[i])) >= SHARED_TEXT for i, n in shared.items()):
                bad.append(label)
        built[split] = frame.drop(bad).reset_index(drop=True)
        print(f"{split:<5} BIPIA: {len(bad)} more rows removed for text shared with another split")
        held += [own for label, own in zip(rows.index, mine) if label not in set(bad)]


def check_documents(built: dict[str, pd.DataFrame], documents: Documents) -> None:
    """From the finished rows, not from how they were made."""
    families: dict[str, set[str]] = {}
    clean = dict(zip(documents.clean["text"], documents.clean["family"]))
    for split, frame in built.items():
        rows = frame[frame["source"].isin(BIPIA_SOURCES)]
        families[split] = {clean[t] if s == "bipia_clean" else documents.family_of(t) for s, t in zip(rows["source"], rows["text"])}
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        assert not families[a] & families[b], f"{a} and {b} share {len(families[a] & families[b])} BIPIA documents"
    print("BIPIA documents: " + ", ".join(f"{len(f):,} {s}" for s, f in families.items()) + "; none in two splits")


BIPIA_SOURCES = ["bipia", "bipia_clean", "bipia_email", "bipia_table"]
SHARED_TEXT = 0.25
SAFE_RATIO = 1.3  # Safe rows per row of the smaller attack class


def limit_safe(train: pd.DataFrame) -> pd.DataFrame:
    """Cut Safe to at most 1.3 times the smaller attack class. Further rewrites
    of the same BIPIA document go first, then general old rows from the largest
    datasets. Corrected rows, Roman Urdu and look-alikes are never cut."""
    sizes = train["label_3class"].value_counts()
    extra = int(sizes[SAFE]) - int(SAFE_RATIO * min(sizes[DIRECT], sizes[INDIRECT]))
    if extra <= 0:
        return train
    rewrites = train[train["source"] == "bipia_clean"]
    rank = rewrites["group"].str.split("-").str[2].astype(int)
    order = rank[rank > 0].sort_values(ascending=False, kind="stable").index[:extra]
    train = train.drop(order)
    print(f"train Safe: {len(order):,} repeated BIPIA rewrites cut")
    left = extra - len(order)
    while left > 0:
        old = train[(train["label_3class"] == SAFE) & train["change"].isna()]
        counts = old["source"].value_counts()
        if counts.empty:
            break
        cut = min(left, max(1, int(counts.iloc[0]) - (int(counts.iloc[1]) if len(counts) > 1 else 0)))
        train = train.drop(old[old["source"] == counts.index[0]].sample(cut, random_state=SEED).index)
        print(f"train Safe: {cut:,} old {counts.index[0]} rows cut")
        left -= cut
    return train.reset_index(drop=True)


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
    if bipia and not public:
        raise ValueError("the BIPIA file needs --public, for the list of attacks")
    documents = Documents(bipia, public / "bipia") if bipia else None
    extra = []
    if documents:
        print(f"BIPIA file: {documents.rows}, {len(documents.names):,} documents, {len(set(documents.family)):,} different; {documents.unplaced:,} clean rewrites left out, their document is not certain; {documents.mislabelled:,} more still hold an attack or an added instruction")
        extra += [bipia_clean(documents), bipia_questions(public, documents)]
    if public:
        comments, left_out = real_roman_urdu(public)
        print(f"Roman Urdu comments: {left_out} left out because they may give orders to an AI")
        extra.append(comments)
    team = team_rows(team_file(public) if public else TEAM_FILE)
    print(f"team Roman Urdu: {sum(map(len, team.values()))} checked sentences")
    Picker.used.clear()
    out, removed = {}, []
    for split in SPLITS:
        old = separate_documents(splits[split], split, documents) if documents else splits[split]
        commands = old.loc[old["source"].isin(COMMAND_SOURCES), "text"].tolist()
        n = {k: max(5, round(v[split] * scale)) for k, v in (("plain", PLAIN_SAFE_ROWS), ("pairs", PAIRS_PER_KIND), ("tool", TOOL_PAIRS), ("everyday", EVERYDAY_ROWS), ("roman_urdu", ROMAN_URDU_ROWS), ("hidden", HIDDEN_TEXT_ROWS))}
        kept, gone = correct(old, approved, n["plain"])
        if split == "test" and "plain_harmful" in approved and len(removed) and not (kept["change"] == "plain harmful to Safe").any():
            # The test file has no WildJailbreak, so this change would go
            # unmeasured. Borrow validation rows that were going to be removed.
            spare = removed[-1]
            borrowed = spare.loc[pick_varied(spare.loc[~spare["text"].str.contains(_NEVER_KEEP), "text"], n["plain"])]
            removed[-1] = spare.drop(borrowed.index)
            kept = pd.concat([kept, borrowed.drop(columns="split").assign(label_3class=SAFE, subtype=None, change="plain harmful to Safe")], ignore_index=True)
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
    if documents:
        drop_shared_text(out, documents)
    out["train"] = limit_safe(limit_shares(out["train"]))
    check(out)
    if documents:
        check_documents(out, documents)
    build.removed = pd.concat(removed, ignore_index=True)  # for the review files
    return out


def write_review(built: dict[str, pd.DataFrame], output: Path) -> None:
    """Counts per class and source, and 20 random rows of every change."""
    folder = output / "review"
    folder.mkdir(parents=True, exist_ok=True)
    everything = pd.concat([f.assign(split=s) for s, f in built.items()], ignore_index=True)
    everything["language (estimated)"] = everything["text"].map(language)
    counts = everything.groupby(["split", "label_3class", "language (estimated)", "source"]).size().rename("rows")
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
    print(everything.groupby(["split", "language (estimated)", "label_3class"]).size().unstack(fill_value=0).to_string())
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


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_built(folder: Path, allow_unfinished: bool = False) -> dict[str, pd.DataFrame]:
    """The finished files, checked against the manifest written with them."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if not manifest["complete"] and not allow_unfinished:
        raise SystemExit("This is not the finished dataset: it was built without all of its sources.")
    out = {}
    for name, expected in manifest["splits"].items():
        path = folder / f"{name}.parquet"
        if not path.exists() or sha256(path) != expected["sha256"]:
            raise SystemExit(f"{name}.parquet is missing or was not uploaded completely. Upload it again.")
        out[name] = pd.read_parquet(path)
        print(f"{name:<15} {len(out[name]):>7,} rows  {out[name]['label_3class'].value_counts().to_dict()}")
    if any(drop_protected(out[name])[1] for name in ("train", "val")):
        raise SystemExit("A test prompt is in the training data.")
    print("files complete, and no test prompt in train or val")
    return out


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
    manifest = {"approved": args.approve, "sample_only": args.sample, "complete": bool(args.bipia and args.public and not args.sample), "splits": {}}
    for name, frame in built.items():
        path = args.output / f"{name}.parquet"
        frame.to_parquet(path, index=False)
        manifest["splits"][name] = {"rows": len(frame), "sha256": sha256(path), "labels": frame["label_3class"].value_counts().to_dict(), "sources": frame["source"].value_counts().to_dict()}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"wrote {', '.join(built)} to {args.output}")


if __name__ == "__main__":
    main()
