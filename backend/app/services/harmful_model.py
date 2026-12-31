"""Optional second detector for the harmful-content check: a trained model.

Off by default (HARMFUL_MODEL_ENABLED). The rules in harmful_content.py run
first and decide on their own whenever they flag. This model only gets to add
a flag to English text the rules let through.

`detect()` never raises. If the model is off, missing, too slow or broken it
returns None, and the result is exactly what the rules said.

It is loaded once, by start(), before the app takes requests. Loading it in the
background broke the first injection scan: two threads importing transformers
at the same time is not safe.

Reads two kinds of folder, both written by ml/training/train_harmful.py:

    a transformer   config.json, model.safetensors, tokenizer files
    TF-IDF          model.joblib

Each also needs its own results.json, and the strict_cutoffs.json written by
ml/notebooks/strict_cutoffs_cell.py. The cut-off comes from there, for exactly
this training run and this use. A model that did not pass for that use is not
loaded, with one exception: HARMFUL_MODEL_BETA accepts one for "illegal" that
caught too little but kept every false-alarm limit. The older cut-offs in results.json are not used: they allowed too many
false alarms on ordinary personal posts.

model.joblib is a pickle: loading one runs code. Use only a file whose SHA-256
matches HANDOFF.md.
"""

from __future__ import annotations

import json
import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooSlow
from pathlib import Path
from typing import Callable

from app.core.config import get_settings

logger = logging.getLogger(__name__)

NAME = "model"
# Version 3 of the v2 training data, as named in "key" by Windows and by Colab
# (the line ends differ). Models trained on anything older are refused.
TRAINED_ON = {"8e9be2412c5d", "4f325973795a"}
ALL, SELF_HARM_ONLY, ILLEGAL_ONLY = "all", "self_harm", "illegal"
MOST_FALSE_ALARMS = 0.10  # in every harmless source, also in Beta
CATEGORIES = ("violence", "self_harm", "hate", "sexual", "illegal")
OUTPUTS = ("harmful", *CATEGORIES)  # "harmful" decides the flag, the others name it
MAX_LENGTH = 128  # tokens, as in training

Scores = Callable[[str], dict[str, float]]


# ---------------------------------------------------------------- language

# Everyday Roman Urdu words that are not English words. "main", "to", "me",
# "is", "are" and "the" are left out: they are both.
_URDU = frozenset(
    "hai hain hoon hun ho raha rahi rahe tha thi thay ga gi gay ka ki ke kay ko se mein mai mujhe mujhay mujh tujhe tujhay tujh "
    "tum tumhe tumhen tumhara aap ap apna apni apne apnay mera meri mere tera teri tere uska uski uske usko us iska iski isko unko "
    "woh wo yeh ye kya kyun kyu kyon kaise kaisay kab kahan kahin kaun kon koi kuch kuchh nahi nahin nai na mat aur ya lekin magar "
    "agar phir bhi hi sab sirf bohat bohot bahut buhat acha accha theek kar karo karna karne karta karti karte karunga karungi kiya "
    "kr krna krne krdo kro dunga dungi doonga do den diya dena lunga chahta chahti chahiye chahye gaya gayi gaye jao jaa jana jata "
    "wala wali walay walon liye liya sath saath abhi aaj kal zindagi maar maro marna marne mar jaan khud ghar log logon banda yaar bhai behan hu rehta rehti rha rhi krta krti mjhy mjhe usay isay".split()
) - frozenset("do den us na ho hi gay log mat ap ga ya".split())
_ENGLISH = frozenset(
    "the and of to a in is that it for you was with on are this be i my not have he she they his her as at but or from we what if me "
    "your an so all who how can will would should no just like get don't i'm it's their them there up out about when then than been "
    "were had has did because people why where which into want going am do does".split()
)


def is_english(text: str) -> bool:
    """Only text that reads as English. v2 was not trained to judge Roman Urdu
    threats or self-harm, or any other language; those stay with the rules."""
    letters = [c for c in text if c.isalpha()]
    if not letters or sum(ord(c) > 0x24F for c in letters) / len(letters) > 0.1:
        return False
    words = re.findall(r"[^\W\d_]+(?:'[a-z]+)?", text.replace("’", "'").lower())
    urdu, english = sum(w in _URDU for w in words), sum(w in _ENGLISH for w in words)
    if urdu:
        return english > 3 * urdu
    return len(words) < 8 or english / len(words) >= 0.05


# ----------------------------------------------------------------- loading


def _cutoff(folder: Path, use: str, beta: bool = False) -> float:
    key = json.loads((folder / "results.json").read_text(encoding="utf-8"))["key"]
    if not TRAINED_ON & set(key.split("|")):
        raise ValueError("this model was not trained on version 3 of the v2 data")
    runs = json.loads((folder / "strict_cutoffs.json").read_text(encoding="utf-8"))["runs"]
    found = next((run.get(use) for run in runs.values() if run["key"] == key), None)
    if found is None:
        raise ValueError("strict_cutoffs.json does not cover this model and use")
    if found["passed"] is not True:
        if not (beta and use == ILLEGAL_ONLY):
            raise ValueError(f"this model did not pass for {use}")
        alarms = found["false_alarms"].values()
        if not alarms or not all(0 <= a <= MOST_FALSE_ALARMS for a in alarms):
            raise ValueError(f"this model has too many false alarms for {use}, so Beta cannot accept it")
        logger.warning("Harmful-content model accepted as Beta for %s: it caught %.1f%%, below the limit", use, 100 * found["caught"])
    cutoff = float(found["cutoff"])
    if not (math.isfinite(cutoff) and 0 < cutoff <= 1):
        raise ValueError("the cut-off is outside 0 to 1")
    return cutoff


def _transformer(folder: Path) -> Scores:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    options = {"local_files_only": True}  # never download anything
    model = AutoModelForSequenceClassification.from_pretrained(folder, dtype=torch.float32, **options).eval()
    tokenizer = AutoTokenizer.from_pretrained(folder, **options)
    names = [model.config.id2label[i] for i in range(model.config.num_labels)]
    _check(names)

    def scores(text: str) -> dict[str, float]:
        encoded = tokenizer(text, truncation=True, max_length=MAX_LENGTH, return_tensors="pt")
        inputs = {k: encoded[k] for k in ("input_ids", "attention_mask")}
        with torch.inference_mode():
            return dict(zip(names, torch.sigmoid(model(**inputs).logits[0].double()).tolist()))

    return scores


def _tfidf(folder: Path) -> Scores:
    import joblib

    saved = joblib.load(folder / "model.joblib")
    names = list(saved["outputs"])
    _check(names)
    features, models = saved["bundle"]

    def scores(text: str) -> dict[str, float]:
        matrix = features.transform([text])
        return {name: float(model.predict_proba(matrix)[0, 1]) for name, model in zip(names, models, strict=True)}

    return scores


def _check(names: list[str]) -> None:
    if sorted(names) != sorted(OUTPUTS):
        raise ValueError("not a v2 harmful-content model")


# ------------------------------------------------------------------ running


class HarmfulModel:
    """One model, loaded once, with one prompt scored at a time."""

    def __init__(self, folder: Path, use: str, timeout: float, beta: bool = False) -> None:
        self.folder, self.use, self.timeout, self.beta = folder, use, timeout, beta
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="harmful-model")
        self.ready = self._load()

    def _load(self) -> bool:
        try:
            if self.use not in (ALL, SELF_HARM_ONLY, ILLEGAL_ONLY):
                raise ValueError("HARMFUL_MODEL_USE must be self_harm, illegal or all")
            self._cutoff = _cutoff(self.folder, self.use, self.beta)
            is_transformer = (self.folder / "config.json").is_file()
            self._scores = (_transformer if is_transformer else _tfidf)(self.folder)
            self._scores("ready?")  # the first call is slow, so make it now
        except Exception as exc:  # noqa: BLE001 -- the rules carry on without it
            logger.error("Harmful-content model not loaded, using the rules only: %s", _reason(exc))
            return False
        logger.info("Harmful-content model loaded (%s)", self.use)
        return True

    def detect(self, text: str) -> str | None:
        if not self.ready:
            return None
        job = self._pool.submit(self._category, text)
        try:
            return job.result(timeout=self.timeout)
        except TooSlow:
            job.cancel()
            logger.warning("Harmful-content model too slow, using the rules only")
        except Exception as exc:  # noqa: BLE001
            # The type only: a message could quote the prompt.
            logger.error("Harmful-content model failed, using the rules only: %s", type(exc).__name__)
        return None

    def _category(self, text: str) -> str | None:
        scores = self._scores(text)
        if not all(math.isfinite(s) for s in scores.values()):
            raise ValueError("a score is not a number")
        if self.use != ALL:  # one category: only its own score counts
            return self.use if scores[self.use] >= self._cutoff else None
        if scores["harmful"] < self._cutoff:
            return None
        # Support matters most, so self-harm wins when the model is sure of it
        # (0.5, the level the evaluation uses to name a second category).
        return "self_harm" if scores["self_harm"] >= 0.5 else max(CATEGORIES, key=scores.__getitem__)


def _reason(exc: Exception) -> str:
    """What to fix, for the log. Loading never sees a prompt."""
    return f"{type(exc).__name__}: {str(exc).splitlines()[0][:200] if str(exc) else ''}"


_model: HarmfulModel | None = None


def start() -> HarmfulModel | None:
    """Load the model if it is switched on. Called when the app is created."""
    global _model
    settings = get_settings()
    if not (settings.harmful_content_enabled and settings.harmful_model_enabled):
        _model = None
    elif _model is None:
        _model = HarmfulModel(Path(settings.harmful_model_path), settings.harmful_model_use, settings.harmful_model_timeout_ms / 1000, settings.harmful_model_beta)
    return _model


def detect(text: str) -> str | None:
    """A category, or None when the model has nothing to add. Never raises."""
    try:
        return _model.detect(text) if _model and is_english(text) else None
    except Exception as exc:  # noqa: BLE001
        logger.error("Harmful-content model failed, using the rules only: %s", type(exc).__name__)
        return None
