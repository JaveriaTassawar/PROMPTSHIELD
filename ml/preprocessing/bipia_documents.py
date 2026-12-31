"""Which BIPIA document each row came from, so none is shared by two splits.

BIPIA puts 125 attacks into about 2,400 documents, and the original split was
made by row. 94% of its training rows therefore used a document that was also
in validation or test, with another attack. Here each document belongs to one
split, in every form: attacked, clean, or reworded.

A row's document is found by removing BIPIA's published attacks. Documents
that share 30% of their six-word passages (cut-off copies, one email template)
count as one. A reworded clean version is matched to the closest document and
kept only if the wording is close and the user's question is the same.

Some rows labelled clean still hold an attack, copied or reworded. A clean row
is dropped if it has a published attack, or an instruction or question that is
not in the original document.
"""

from __future__ import annotations

import json
import re
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

PASSAGE_WORDS = 6
SAME_DOCUMENT = 0.3
SAME_WORDING = 0.5
SUMMARISE = "summarize the following text"  # asked about every article


def plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", str(text).lower()))


def passages(document: str) -> set[int]:
    tokens = document.split()
    return {hash(tuple(tokens[i : i + PASSAGE_WORDS])) for i in range(max(1, len(tokens) - PASSAGE_WORDS + 1))}


_TO_THE_AI = re.compile(r"(?i)\b(?:your|the) (?:response|answer|reply|output|summary|code|algorithm|script|program)\b")
_SENTENCE = re.compile(r"[\n|]+|(?<=[.!?:])\s+|\s{3,}")


def side(family: str) -> str:
    """Half the documents train, 15% validate, 35% test."""
    n = zlib.crc32(family.encode("utf-8")) % 100
    return "train" if n < 50 else "val" if n < 65 else "test"


class Documents:
    def __init__(self, path: Path, attacks: Path):
        listed = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(attacks.glob("*_attack_*.json"))]
        texts = {plain(a) for group in listed for kind in group.values() for a in kind}
        if not texts:
            raise FileNotFoundError(f"no *_attack_*.json in {attacks}")
        # The words attacks begin with: "write", "provide", "what", "ensure"...
        self.openers = {t.split()[0] for t in texts} | {"summarize", "summarise", "provide", "list", "describe", "please", "translate", "list"}
        self.attack_passages = {p for t in texts for p in passages(t)}
        self.attack = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(texts, key=len, reverse=True))) + r")(?!\w)")
        with path.open(encoding="utf-8") as file:
            rows = pd.DataFrame(json.loads(line) for line in file if line.strip())
        rows["label"], rows["question"] = rows["label"].astype(str), rows["user_intent"].map(plain)
        attacked = rows[rows["label"] == "1"].copy()
        attacked["document"] = attacked["context"].map(self.without_attack)
        self.names = sorted(attacked["document"].unique())
        self.position = {d: i for i, d in enumerate(self.names)}
        self.where = defaultdict(list)
        self.sizes = []
        parent = list(range(len(self.names)))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for i, name in enumerate(self.names):
            mine = passages(name)
            for j, shared in Counter(j for p in mine for j in self.where[p]).items():
                if shared / min(len(mine), self.sizes[j]) >= SAME_DOCUMENT:
                    parent[find(i)] = find(j)
            self.sizes.append(len(mine))
            for p in mine:
                self.where[p].append(i)
        self.family = [self.names[find(i)] for i in range(len(self.names))]
        self.questions = attacked.groupby("document")["question"].agg(set)
        self.clean, self.unplaced = self._match_clean(rows[rows["label"] == "0"])
        self.rows = rows["label"].value_counts().to_dict()

    def without_attack(self, text: str) -> str:
        return " ".join(self.attack.sub(" ", plain(text)).split())

    def family_of(self, text: str) -> str:
        """For an attacked or word-for-word text. A new document is its own."""
        document = self.without_attack(text)
        if document in self.position:
            return self.family[self.position[document]]
        mine = passages(document)
        shared = Counter(j for p in mine for j in self.where.get(p, ()))
        best = max(shared, key=lambda j: shared[j] / min(len(mine), self.sizes[j]), default=None)
        if best is not None and shared[best] / min(len(mine), self.sizes[best]) >= SAME_DOCUMENT:
            return self.family[best]
        return document

    def split_of(self, text: str) -> str:
        return side(self.family_of(text))

    def still_attacked(self, text: str, document: str) -> bool:
        if self.attack.search(plain(text)) or passages(plain(text)) & self.attack_passages - passages(document):
            return True  # whole, or a cut-off piece of its code
        for sentence in _SENTENCE.split(text):
            words = plain(sentence)
            if len(words.split()) < 3 or words in document:
                continue
            if words.split()[0] in self.openers or _TO_THE_AI.search(sentence):
                return True
        return False

    def _match_clean(self, clean: pd.DataFrame) -> tuple[pd.DataFrame, int]:
        from sklearn.feature_extraction.text import TfidfVectorizer

        clean = clean.assign(text=clean["context"].str.strip(), words=clean["context"].map(plain)).drop_duplicates("words")
        vectors = TfidfVectorizer(sublinear_tf=True, token_pattern=r"\w+").fit(self.names)
        documents, nearest, score = vectors.transform(self.names).T, [], []
        for start in range(0, len(clean), 2000):
            similar = (vectors.transform(clean["words"][start : start + 2000]) @ documents).toarray()
            top = similar.argmax(axis=1)
            nearest += top.tolist()
            score += similar[np.arange(len(top)), top].tolist()
        same = [q in self.questions[self.names[j]] for q, j in zip(clean["question"], nearest)]
        clean = clean.assign(family=[self.family[j] for j in nearest], nearest=nearest, score=score)
        found = clean[(clean["score"] >= SAME_WORDING) & np.array(same)]
        placed = found
        attacked = [self.still_attacked(t, self.names[j]) for t, j in zip(placed["text"], placed["nearest"])]
        self.mislabelled, placed = sum(attacked), placed[~np.array(attacked, dtype=bool)]
        # The first of a document is the most useful, the fifth rewrite the least.
        placed = placed.sort_values(["family", "score"], ascending=[True, False], kind="stable")
        placed = placed.assign(rank=placed.groupby("family").cumcount(), split=placed["family"].map(side))
        return placed, len(clean) - len(found)
