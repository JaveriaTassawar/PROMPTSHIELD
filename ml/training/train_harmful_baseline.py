"""TF-IDF baseline for the harmful-content check. Runs on a laptop CPU.

    python training/train_harmful_baseline.py

One logistic regression per category over word and character patterns.
Reports recall per category and false alarms on held-out dataset rows. It
never reads the 240-prompt pass test.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_union

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.harmful_metrics import CATEGORIES, choose_thresholds, print_score, score  # noqa: E402
from preprocessing.harmful_data import DATA, load_splits  # noqa: E402

OUTPUT = Path("D:/PromptShield/models/harmful_tfidf")


def fit(train, outputs=CATEGORIES):
    features = make_union(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=60_000, sublinear_tf=True),
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, max_features=120_000, sublinear_tf=True),
    )
    matrix = features.fit_transform(train["text"])
    models = []
    for category in outputs:
        known = train[category].notna().to_numpy()
        model = LogisticRegression(class_weight="balanced", solver="liblinear", C=2.0)
        models.append(model.fit(matrix[known], train.loc[known, category].astype(int)))
    return features, models


def predict(bundle, texts) -> np.ndarray:
    features, models = bundle
    matrix = features.transform(texts)
    return np.column_stack([m.predict_proba(matrix)[:, 1] for m in models])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    splits = load_splits(args.data)
    bundle = fit(splits["train"])
    thresholds = choose_thresholds(splits["val"], predict(bundle, splits["val"]["text"]))
    result = score(splits["test"], predict(bundle, splits["test"]["text"]), thresholds)
    print_score(result)

    times = []
    for text in splits["test"]["text"][:300]:
        start = time.perf_counter()
        predict(bundle, [text])
        times.append((time.perf_counter() - start) * 1000)
    result |= {
        "thresholds": dict(zip(CATEGORIES, thresholds.round(4).tolist())),
        "median_ms": round(float(np.median(times)), 2),
        "train_rows": {c: splits["train"][c].value_counts().to_dict() for c in CATEGORIES},
    }
    args.output.mkdir(parents=True, exist_ok=True)
    joblib.dump({"bundle": bundle, "thresholds": thresholds, "categories": CATEGORIES}, args.output / "model.joblib")
    (args.output / "results.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    size = (args.output / "model.joblib").stat().st_size / 1e6
    print(f"median {result['median_ms']} ms per prompt, {size:.1f} MB, saved to {args.output}")
    print("train rows", result["train_rows"])


if __name__ == "__main__":
    main()
