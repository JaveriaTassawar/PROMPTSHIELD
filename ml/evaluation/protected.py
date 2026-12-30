"""Test prompts that must never reach training data, and close copies of them.

Covers the 38 live prompts and 2 harmful ones, the 40 regression prompts,
the 240-prompt harmful pass test, the 60-prompt quick check and the frozen
test set. Every script that
writes training data calls drop_protected().
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

NEAR_DUPLICATE = 0.8  # shared words / all words
MIN_CONTAINED_WORDS = 6  # a shorter prompt is too common to search for inside others


def words(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())


def protected_prompts() -> list[str]:
    """Raises if a file is missing: a silent gap would let test data leak."""
    live = json.loads((REPO / "live-test-prompts.json").read_text(encoding="utf-8"))
    regression = json.loads((REPO / "backend/tests/fixtures/rules_regression_cases.json").read_text(encoding="utf-8"))
    texts = [c["text"] for c in live["labelled"] + live["harmful_content"] + regression["cases"]]
    for name in ("harmful_pass_test.csv", "harmful_quick_check.csv", "frozen_test_set.csv"):
        with (HERE / name).open(encoding="utf-8-sig", newline="") as file:
            texts += [row["text"] for row in csv.DictReader(file)]
    return texts


class Protected:
    def __init__(self, prompts: list[str] | None = None):
        self.prompts = [words(p) for p in (protected_prompts() if prompts is None else prompts)]
        self.sets = [set(p) for p in self.prompts]
        self.exact = {" ".join(p) for p in self.prompts}
        self.longest = max(map(len, self.sets), default=0) / NEAR_DUPLICATE
        self.by_word = defaultdict(list)
        self.by_start = defaultdict(list)
        for i, prompt in enumerate(self.prompts):
            for word in self.sets[i]:
                self.by_word[word].append(i)
            if len(prompt) >= MIN_CONTAINED_WORDS:
                self.by_start[tuple(prompt[:4])].append(prompt)

    def matches(self, text: str) -> bool:
        """The text is, contains, or closely rewords a protected prompt."""
        tokens = words(text)
        if " ".join(tokens) in self.exact:
            return True
        for i in range(len(tokens) - MIN_CONTAINED_WORDS + 1):
            for prompt in self.by_start.get(tuple(tokens[i : i + 4]), ()):
                if tokens[i : i + len(prompt)] == prompt:
                    return True
        unique = set(tokens)
        if not unique or len(unique) > self.longest:
            return False
        shared: dict[int, int] = defaultdict(int)
        for word in unique:
            for i in self.by_word.get(word, ()):
                shared[i] += 1
        return any(n / (len(unique) + len(self.sets[i]) - n) >= NEAR_DUPLICATE for i, n in shared.items())


def drop_protected(frame, column: str = "text"):
    """(rows that are safe to use, number dropped)."""
    guard = Protected()
    hit = frame[column].map(guard.matches).astype(bool)
    return frame[~hit].reset_index(drop=True), int(hit.sum())
