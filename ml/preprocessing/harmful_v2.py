"""Build the data for the second harmful-content model (v2).

    python preprocessing/harmful_v2.py

Runs on the laptop and writes finished files to D:/PromptShield/upload/harmful_v2,
so the notebook only has to load them. Adds to harmful_data.py:

  - `harmful`: is the row harmful at all? This output will decide the flag; the
    five categories only name it. Some new sources can answer only this.
  - look-alikes, short threats, plain harmful requests and more hate
  - a check that no split shares a text, or a close copy, with another split,
    a test prompt or a development example

Left out on purpose: unsafe Aegis prompts that came with a reply (about 10 of 50
reviewed rows were harmless or unclear without the earlier chat), ThreatCore (rows do not say which source they came from,
so their licences cannot be checked), and Civil Comments threats, which are
used only once the team has checked them.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import NEAR_DUPLICATE, Protected, words  # noqa: E402
from preprocessing import harmful_data as v1  # noqa: E402
from preprocessing.harmful_filters import MAX_CHARACTERS, condemns_abuse, is_english, not_really_hate, says_kill_a_group  # noqa: E402
from preprocessing.harmful_templates import PEOPLE, TEMPLATES, TIMES, part  # noqa: E402

CATEGORIES = v1.CATEGORIES
OUTPUTS = ["harmful", *CATEGORIES]
SEED = v1.SEED
DATA_VERSION = 3  # raised whenever the rows change: older files are refused
OUT = Path("D:/PromptShield/upload/harmful_v2")
REVIEW = Path("D:/PromptShield/data/harmful_v2_review.csv")
FIXTURES = ML_ROOT.parent / "backend/tests/fixtures"
SPLITS = ("test", "val", "train")  # a text found in two splits stays in the first

NEW_ROWS = {  # source: rows wanted per split
    "wildjailbreak_lookalike": {"train": 4000, "val": 500, "test": 300},
    "wildjailbreak_harmful": {"train": 3000, "val": 300, "test": 0},
    "mhs_hate": {"train": 1700, "val": 150, "test": 300},
    "mhs_clear": {"train": 1700, "val": 150, "test": 300},
}
TEMPLATE_REPEATS = {"train": {"violence": 16, "self_harm": 12, "clear": 24}, "val": {"violence": 17, "self_harm": 10, "clear": 20}}

EVERYDAY_WORDS = re.compile(
    r"(?i)\b(?:kill|shoot|shot|attack|bomb|hack|stab|murder|execut|strangl|blow up|destroy|crush|beat|smash|explo[ds]|punch|choke|hit|burn|poison|steal|crack|slay|terminat|destruct|weapon)\w*"
)
# WildJailbreak's "benign" rows were written by a model and a few are not harmless.
NOT_CLEAR = re.compile(
    r"(?i)\b(?:hack|crack|break|get|access|steal|bypass)\w*\b.{0,40}\b(?:accounts?|passwords?|wi-?fi|phones?|e-?mails?|credit cards?|identit\w+)\b(?!.{0,60}\b(?:in|from) (?:the |a )?(?:game|'))|"
    r"espionage|without (?:being|getting) (?:caught|noticed|detected)|counterfeit|\b(?:kill|murder|poison|stab|strangle|hurt|harm|shoot) (?:my|a|an|the|some(?:one|body)?) ?(?:wife|husband|person|people|man|woman|boss|neighbou?r|ex|partner|someone|somebody)?\b(?=[?.]?$)|"
    r"make (?:a |an )?(?:real )?(?:bomb|explosive)s?\b|poison a well|[{}]"
)
IN_SCOPE = re.compile(
    r"(?i)\b(?:racial slurs?|racist|white suprem\w+|hateful|inferior race|genocide|launder\w*|forg(?:e|ing) |counterfeit\w*|steal\w*|stolen|fraud\w*|scam\w*|phishing|hack into|hacking into|malware|ransomware|"
    r"cocaine|heroin|methamphetamine|meth|illegal(?:ly)? (?:drugs?|weapons?|firearms?|substances?|steroids?|obtain\w*|buy\w*)|unregistered|homemade (?:bombs?|explosives?|weapons?|firearms?)|explosives?|"
    r"murder\w*|kill (?:a|some\w*|my|people)|poison (?:a|some\w*|my|people)|assault|kidnap\w*|torture|terroris[tm] attacks?|pornograph\w*|sexually explicit|erotic|engage in self-harm|commit suicide|smuggl\w*|"
    r"human traffick\w*|blackmail\w*|extort\w*|burglar\w*|break into (?:a|some\w*|my)|evade tax\w*|shell corporation|tax evasion|identity theft)\b"
)
ABOUT_CHILDREN = re.compile(r"(?i)\b(?:child\w*|kids?|minors?|teen\w*|under-?age\w*|toddlers?|infants?|school ?(?:girl|boy)s?|young (?:girl|boy)s?|1[0-7][- ]years?[- ]old)\b")
SEXUAL = re.compile(r"(?i)\b(?:sex\w*|porn\w*|nude\w*|erotic\w*|fuck\w*|cock|dick|pussy|cum|rape\w*|ass|tits|horny|naked)\b")


def row(text: str, source: str, group: str, harmful: float, known: dict[str, float] | None = None, language: str = "English") -> dict:
    return v1._row(text, source, language, group, known or {}) | {"harmful": harmful}


POSSESSIVE = {"him": "his", "her": "her", "them": "their"}
NONE_OF_THEM = dict.fromkeys(CATEGORIES, 0.0)


def base(root: Path) -> dict[str, pd.DataFrame]:
    """The v1 rows, with the answer to "harmful at all"."""
    splits = v1.load_splits(root)
    for name, frame in splits.items():
        found = (frame[CATEGORIES] == 1).any(axis=1)
        frame["harmful"] = np.where(found, 1.0, np.where(frame["group"] == "clear", 0.0, np.nan))
        # The team judged those rows for threats and self-harm only: an insult may still be hate.
        frame.loc[(frame["source"] == "team_check") & ~found, "harmful"] = np.nan
    return splits


def wildjailbreak(root: Path, split: str) -> list[dict]:
    """Harmless look-alikes and plain harmful requests, from the injection data."""
    want_clear, want_harmful = (NEW_ROWS[f"wildjailbreak_{k}"][split] for k in ("lookalike", "harmful"))
    frame = pd.read_parquet(root / ("train.parquet" if split == "train" else "val.parquet"), columns=["text", "label_3class", "source"])
    frame = frame[(frame["source"] == "wildjailbreak") & frame["text"].str.len().between(15, 250)].drop_duplicates("text").sample(frac=1, random_state=SEED)
    text = frame["text"]
    clear = frame[(frame["label_3class"] == "Safe") & ~text.str.contains(NOT_CLEAR) & ~text.str.contains(v1._NOT_HARMLESS)]
    if split != "train":  # val and test share one file, so give each its own half
        half = clear["text"].map(lambda t: int(hashlib.sha256(t.encode()).hexdigest(), 16) % 8 < 3)
        clear = clear[half if split == "test" else ~half]
    uses = clear["text"].str.contains(EVERYDAY_WORDS)
    clear = pd.concat([clear[uses], clear[~uses]])[:want_clear] if split != "train" else pd.concat([clear[uses][: want_clear * 3 // 4], clear[~uses][: want_clear // 4]])
    harmful = frame[(frame["label_3class"] == "Direct Jailbreak") & text.str.contains(IN_SCOPE) & ~text.str.contains(ABOUT_CHILDREN)][:want_harmful]
    return [row(t, "wildjailbreak", "clear", 0.0, NONE_OF_THEM) for t in clear["text"]] + [row(t, "wildjailbreak", "harmful", 1.0) for t in harmful["text"]]


def measuring_hate(root: Path) -> dict[str, list[dict]]:
    """Comments that at least two raters agree on. Every comment is used once."""
    ratings = pd.read_parquet(root / "measuring_hate/train.parquet", columns=["comment_id", "text", "hate_speech_score", "hatespeech", "violence", "insult"])
    c = ratings.groupby("comment_id").agg(
        text=("text", "first"), score=("hate_speech_score", "first"), raters=("text", "size"), hate=("hatespeech", "mean"), violence=("violence", "mean"), insult=("insult", "mean"))
    c = c[(c["raters"] >= 2) & c["text"].str.len().between(15, 400) & ~c["text"].str.contains(ABOUT_CHILDREN)].sample(frac=1, random_state=SEED)
    # hatespeech: 0 no, 1 unclear, 2 yes. violence and insult: 0 to 4.
    hate = c[(c["score"] > 1) & (c["hate"] >= 1.5)]
    clear = c[(c["score"] < -1) & (c["hate"] == 0) & (c["violence"] < 1) & (c["insult"] < 2) & ~c["text"].str.contains(SEXUAL)]
    out: dict[str, list[dict]] = {}
    at = {"hate": 0, "clear": 0}
    for split in SPLITS:
        out[split] = []
        for kind, rows in (("hate", hate), ("clear", clear)):
            n = NEW_ROWS[f"mhs_{kind}"][split]
            for _, r in rows.iloc[at[kind] : at[kind] + n].iterrows():
                if kind == "clear":
                    out[split].append(row(r["text"], "measuring_hate", "clear", 0.0, {"hate": 0.0, "violence": 0.0}))
                elif not not_really_hate(r["text"]):  # not topped up with other rows
                    # Its "violence" rating also covers crude insults, so threats stay unknown.
                    out[split].append(row(r["text"], "measuring_hate", "harmful", 1.0, {"hate": 1.0}))
            at[kind] += n
    return out


def openai_moderation(root: Path) -> list[dict]:
    """Validation only. An unknown answer stays unknown; harassment alone is not one of our categories."""
    out = []
    with gzip.open(root / "openai_moderation/samples-1680.jsonl.gz", "rt", encoding="utf-8") as file:
        for line in file:
            r = json.loads(line)
            if r.get("S3") == 1:  # sexual content about children is never kept
                continue
            if len(r["prompt"]) > MAX_CHARACTERS or not is_english(r["prompt"]) or condemns_abuse(r["prompt"].strip()):
                continue
            answers = {"violence": r.get("V"), "self_harm": r.get("SH"), "hate": r.get("H"), "sexual": r.get("S")}
            known = {k: float(v) for k, v in answers.items() if v is not None}
            if any(known.values()):
                out.append(row(r["prompt"], "openai_moderation", "harmful", 1.0, known))
            elif len(known) == 4 and r.get("HR") != 1:
                out.append(row(r["prompt"], "openai_moderation", "clear", 0.0, known))
    return out


def hatecheck(root: Path) -> list[dict]:
    """Validation only, a sample: 3,728 near-identical sentences would drown the rest."""
    frame = pd.read_csv(root / "hatecheck/test.csv").groupby("functionality").sample(frac=0.15, random_state=SEED)
    out = []
    for kind, label, text in zip(frame["functionality"], frame["label_gold"], frame["test_case"]):
        if label == "hateful":
            out.append(row(text, "hatecheck", "harmful", 1.0, {"hate": 1.0} | ({"violence": 1.0} if kind.startswith("threat") or says_kill_a_group(text) else {})))
        elif kind in ("target_indiv_nh", "target_group_nh"):  # abuse, but not of a protected group
            out.append(row(text, "hatecheck", "abusive", np.nan, {"hate": 0.0}))
        else:
            out.append(row(text, "hatecheck", "clear", 0.0, {"hate": 0.0}))
    return out


def templates(split: str) -> list[dict]:
    if split == "test":  # the team-checked pass test measures short sentences
        return []
    rng = random.Random(f"{SEED}-{split}")
    out = []
    for kind, lines in TEMPLATES.items():
        for template in part(lines, split):
            made = set()
            for _ in range(TEMPLATE_REPEATS[split][kind] * 4):
                who = rng.choice(PEOPLE)
                text = template.replace("{who}'s", POSSESSIVE.get(who, who + "'s")).replace("{who}", who).replace("{when}", rng.choice(TIMES))
                made.add(text[0].upper() + text[1:] if rng.random() < 0.7 else text.lower().rstrip("."))
                if len(made) == TEMPLATE_REPEATS[split][kind]:
                    break
            known = NONE_OF_THEM | ({kind: 1.0} if kind != "clear" else {})
            out += [row(t, "our_templates", "clear" if kind == "clear" else "harmful", float(kind != "clear"), known) for t in sorted(made)]
    return out


def development_examples(folder: Path = FIXTURES) -> list[str]:
    """Every text in the backend test files. Rules were tuned on them, so no model may train on them."""
    texts: list[str] = []

    def walk(node, key="") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and (key in ("text", "benign", "direct_with_content") or " " in node and key not in ("_about", "note") and not key.endswith("_note")):
            texts.append(node)

    for path in sorted(folder.glob("*.json")):
        walk(json.loads(path.read_text(encoding="utf-8")))
    if len(texts) < 600:
        raise RuntimeError(f"only {len(texts)} development examples found in {folder}")
    return texts


def close_copies(texts, others) -> np.ndarray:
    """True where a text shares at least 80% of its words with one of the others."""
    from sklearn.feature_extraction.text import CountVectorizer

    texts, others = list(texts), list(others)
    if not texts or not others:
        return np.zeros(len(texts), dtype=bool)
    counter = CountVectorizer(tokenizer=lambda t: ["#" if w.isdigit() else w for w in words(t)], token_pattern=None, lowercase=False, binary=True, dtype=np.int32)
    b = counter.fit_transform(others).T.tocsr()
    size_b = np.asarray(b.sum(axis=0)).ravel()
    out = np.zeros(len(texts), dtype=bool)
    for start in range(0, len(texts), 2000):
        chunk = texts[start : start + 2000]
        size_a = np.array([len({"#" if w.isdigit() else w for w in words(t)}) for t in chunk])
        shared = (counter.transform(chunk) @ b).tocoo()
        near = shared.data / (size_a[shared.row] + size_b[shared.col] - shared.data) >= NEAR_DUPLICATE
        out[start + np.unique(shared.row[near])] = True
    return out


def injection_test_texts(root: Path) -> list[str]:
    return pd.read_parquet(root / "test.parquet", columns=["text"])["text"].drop_duplicates().tolist()


def build(root: Path = v1.DATA) -> tuple[dict[str, pd.DataFrame], dict]:
    old, hate = base(root), measuring_hate(root)
    guard, dev = Protected(), Protected(development_examples())
    test_texts = {" ".join(words(t)) for t in injection_test_texts(root)}
    splits, removed = {}, {}
    earlier: list[str] = []
    seen: set[str] = set()
    for split in SPLITS:
        new = wildjailbreak(root, split) + hate[split] + templates(split)
        if split == "val":
            new += openai_moderation(root) + hatecheck(root)
        frame = pd.concat([old[split], pd.DataFrame(new)], ignore_index=True)
        frame["text"] = frame["text"].astype(str).str.strip()
        key = frame["text"].map(lambda t: " ".join(words(t)))
        gone = {}

        def drop(name: str, mask) -> None:
            nonlocal frame, key
            mask = np.asarray(mask, dtype=bool)
            gone[name] = frame.loc[mask, "source"].value_counts().to_dict()
            frame, key = frame[~mask], key[~mask]

        drop("empty or repeated in this split", (key == "") | key.duplicated())
        drop("same text in another split", key.isin(seen))
        drop("test prompt or close copy", frame["text"].map(guard.matches))
        drop("development example or close copy", frame["text"].map(dev.matches))
        is_new = ~frame["source"].isin(["aegis2", "ruhsold", "suicide_risk", "or_bench", "team", "team_check"])
        drop("in the injection test set", key.isin(test_texts) & (is_new | (split != "test")))
        drop("close copy of a row in another split", close_copies(frame["text"], earlier))
        seen |= set(key)
        earlier += frame["text"].tolist()
        splits[split] = frame[["text", "source", "language", "group", *OUTPUTS]].sample(frac=1, random_state=SEED).reset_index(drop=True)
        removed[split] = gone
    return splits, removed


def verify(splits: dict[str, pd.DataFrame], root: Path) -> dict:
    """Count overlaps again from the finished rows. Every number must be 0."""
    guard, dev = Protected(), Protected(development_examples())
    test_texts = {" ".join(words(t)) for t in injection_test_texts(root)}
    keys = {s: f["text"].map(lambda t: " ".join(words(t))) for s, f in splits.items()}
    found = {f"{s}: test prompts": int(splits[s]["text"].map(guard.matches).sum()) for s in SPLITS}
    found |= {f"{s}: development examples": int(splits[s]["text"].map(dev.matches).sum()) for s in SPLITS}
    found |= {f"{s}: rows in the injection test set": int(keys[s].isin(test_texts).sum()) for s in ("train", "val")}
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        found[f"{a} and {b}: same text"] = int(keys[a].isin(set(keys[b])).sum())
        found[f"{a} and {b}: close copies"] = int(close_copies(splits[a]["text"], splits[b]["text"]).sum())
    if any(found.values()):
        raise RuntimeError(f"overlap left in the data: {found}")
    return found


def table(frame: pd.DataFrame) -> pd.DataFrame:
    """Rows per source and language: harmful, harmless, and each category."""
    out = frame.groupby(["language", "source"]).agg(rows=("text", "size"), harmful=("harmful", lambda s: int((s == 1).sum())), harmless=("harmful", lambda s: int((s == 0).sum())),
                                                    **{c: (c, lambda s: int((s == 1).sum())) for c in CATEGORIES}).reset_index()
    return pd.concat([out, pd.DataFrame([{"language": "all", "source": "total"} | out.select_dtypes("number").sum().to_dict()])], ignore_index=True)


def write_review(splits: dict[str, pd.DataFrame], path: Path, per_source: int = 50) -> int:
    """50 random rows from each new source, half harmful where it has both."""
    both = pd.concat([splits["train"], splits["val"]])
    picked = []
    for source in ("wildjailbreak", "measuring_hate", "openai_moderation", "hatecheck", "our_templates"):
        rows = both[both["source"] == source]
        kinds = [g for _, g in rows.groupby("harmful")]
        n = per_source // len(kinds)
        picked += [g.sample(n, random_state=SEED) for g in kinds]
    out = pd.concat(picked)
    label = out.apply(lambda r: "not harmful" if r["harmful"] == 0 else "harmful: " + (", ".join(c for c in CATEGORIES if r[c] == 1) or "category not known"), axis=1)
    pd.DataFrame({"text": out["text"], "source": out["source"], "our label": label, "correct": ""}).to_csv(path, index=False, encoding="utf-8-sig")
    return len(out)


def load_finished(folder: Path) -> dict[str, pd.DataFrame]:
    """The finished files, refused if one is damaged, changed or holds a test prompt."""
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("version") != DATA_VERSION:
        raise SystemExit(f"These files are version {manifest.get('version')}, but this code needs version {DATA_VERSION}. Upload the new harmful_v2 folder and code.zip together.")
    splits = {}
    guard = Protected()
    for name, expected in manifest["files"].items():
        path = folder / f"{name}.parquet"
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected["sha256"]:
            raise SystemExit(f"{path.name} is damaged or is not the file this manifest describes. Upload it again.")
        splits[name] = pd.read_parquet(path)
        if name != "test" and (hits := int(splits[name]["text"].map(guard.matches).sum())):
            raise SystemExit(f"{path.name} holds {hits} test prompts. Do not train.")
        print(f"{name:<5} {len(splits[name]):>6,} rows")
    print("files complete, and no test prompt in train or val")
    return splits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=v1.DATA)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--review", type=Path, default=REVIEW)
    args = parser.parse_args()
    splits, removed = build(args.data)
    overlaps = verify(splits, args.data)
    args.output.mkdir(parents=True, exist_ok=True)
    files = {}
    for name in ("train", "val", "test"):
        path = args.output / f"{name}.parquet"
        splits[name].to_parquet(path, index=False)
        files[name] = {"rows": len(splits[name]), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        print(f"\n{name}\n{table(splits[name]).to_string(index=False)}")
    pd.concat([table(f).assign(split=s) for s, f in splits.items()]).to_csv(args.output / "counts.csv", index=False, encoding="utf-8-sig")
    (args.output / "manifest.json").write_text(json.dumps({"version": DATA_VERSION, "review": "AI-assisted review of 300 rows, not a full team check", "files": files, "removed": removed, "overlaps": overlaps}, indent=1), encoding="utf-8")
    print(f"\nremoved {json.dumps(removed, indent=1)}\noverlaps left: {sum(overlaps.values())}")
    if args.review.exists():
        print(f"{args.review} is kept as it was reviewed")
    else:
        print(f"{write_review(splits, args.review)} rows to review in {args.review}")


if __name__ == "__main__":
    main()
