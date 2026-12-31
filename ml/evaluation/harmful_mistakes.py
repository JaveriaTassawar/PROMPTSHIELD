"""List what a harmful-content v2 model gets wrong on the validation rows.

    python evaluation/harmful_mistakes.py --model D:/PromptShield/models/harmful_v2

For planning one round of improvements. Prints counts by kind of mistake and
source, and writes every mistake to a CSV on D:, worst first in each group.

It opens val.parquet and nothing else: never test.parquet or a file of test
prompts to be scored. It stops if val.parquet is not the file the manifest
describes, or if any row matches a protected test prompt.

Mistakes on these rows show which kinds of example to add. Do not copy the rows
themselves into training: they choose the cut-offs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.harmful_metrics import CATEGORIES, OUTPUTS, report  # noqa: E402
from evaluation.protected import Protected  # noqa: E402

DATA = Path("D:/PromptShield/upload/harmful_v2")
CSV = Path("D:/PromptShield/data/harmful_v2_mistakes.csv")
MISSED, FALSE_ALARM, WRONG_NAME = "missed", "false alarm", "wrong category"


def load_validation(folder: Path) -> pd.DataFrame:
    path = Path(folder) / "val.parquet"
    expected = json.loads((Path(folder) / "manifest.json").read_text(encoding="utf-8"))["files"]["val"]["sha256"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit("val.parquet is not the file this manifest describes.")
    frame = pd.read_parquet(path)
    if hits := int(frame["text"].map(Protected().matches).sum()):
        raise SystemExit(f"val.parquet holds {hits} test prompts. Nothing was scored.")
    return frame


def score(folder: Path, texts) -> np.ndarray:
    """One column per output, for a transformer or a TF-IDF folder."""
    if (folder / "config.json").is_file():
        from training.train_harmful import load_saved, predict

        model, tokenizer = load_saved(folder)
        names = [model.config.id2label[i] for i in range(model.config.num_labels)]
        scores = predict(model, tokenizer, texts)
    else:
        import joblib

        from training.train_harmful_baseline import predict

        saved = joblib.load(folder / "model.joblib")
        names, scores = list(saved.get("outputs", [])), predict(saved["bundle"], texts)
    if names != OUTPUTS:
        raise SystemExit("This is not a v2 model: its outputs are different.")
    return scores


OUTPUT = {"all": "harmful", "self_harm": "self_harm", "illegal": "illegal"}  # use: the output that decides


def _truth(frame: pd.DataFrame, use: str) -> pd.Series:
    """1, 0 or not known. A harmless row is not illegal, even if nobody said so."""
    truth = frame[OUTPUT[use]]
    return truth.mask(truth.isna() & (frame["harmful"] == 0), 0) if use == "illegal" else truth


def mistakes(frame: pd.DataFrame, scores: np.ndarray, cutoffs: dict, use: str = "all") -> pd.DataFrame:
    """One row per mistake. Rows whose truth is not known are left out."""
    column, cut = scores[:, OUTPUTS.index(OUTPUT[use])], cutoffs[OUTPUT[use]]
    truth, flagged = _truth(frame, use), column >= cut
    kind = pd.Series("", index=frame.index)
    kind[(truth == 1) & ~flagged] = MISSED
    kind[(truth == 0) & flagged] = FALSE_ALARM

    known = frame[CATEGORIES].fillna(0).to_numpy() == 1
    named = scores[:, 1:].argmax(axis=1)
    if use == "all":  # flagged, but the top category is not one of the true ones
        wrong = (truth == 1).to_numpy() & flagged & known.any(axis=1) & ~known[np.arange(len(frame)), named]
        kind[wrong] = WRONG_NAME

    names = np.array(CATEGORIES)
    labels = [" + ".join(names[row]) or "no category given" for row in known]
    # A harmless row that is only judged for one category may be harmful otherwise.
    type_ = np.where((truth == 1).to_numpy(), labels, np.where(known.any(axis=1), ["harmless here, " + x for x in labels], "harmless"))
    out = pd.DataFrame({
        "mistake": kind, "type": type_, "source": frame["source"], "language": frame["language"],
        "model_said": names[named], "score": column.round(4), "cutoff": round(cut, 4), "text": frame["text"],
    })[kind != ""]
    out["distance"] = (out["score"] - out["cutoff"]).abs().round(4)
    return out.sort_values(["mistake", "language", "type", "source", "distance"], ascending=[True, True, True, True, False]).reset_index(drop=True)


def summary(frame: pd.DataFrame, found: pd.DataFrame, use: str = "all") -> pd.DataFrame:
    """Counts per kind and source, with the share of that source's rows."""
    known = _truth(frame, use)
    sizes = {
        truth: frame[known == truth].groupby(["language", "source"]).size() for truth in (0, 1)
    }
    table = found.groupby(["mistake", "language", "type", "source"]).size().rename("rows").reset_index()
    table["share of source"] = [
        f"{row['rows'] / sizes[0 if row['mistake'] == FALSE_ALARM else 1][row['language'], row['source']]:.1%}" for _, row in table.iterrows()
    ]
    return table.sort_values(["mistake", "language", "rows"], ascending=[True, True, False]).reset_index(drop=True)


def strict_cutoffs(file: dict, key: str) -> dict:
    """This model's entry in the file written by notebooks/strict_cutoffs_cell.py."""
    run = next((r for r in file["runs"].values() if r["key"] == key), None)
    if run is None:
        raise SystemExit("strict_cutoffs.json does not cover this model.")
    # Without a usable cut-off nothing is flagged.
    return {output: run[use]["cutoff"] or 2.0 for use, output in OUTPUT.items() if use in run}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", type=Path, required=True, help="the final folder, or runs/tfidf")
    parser.add_argument("--use", choices=list(OUTPUT), default="all")
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=CSV)
    args = parser.parse_args()

    frame = load_validation(args.data)
    results = json.loads((args.model / "results.json").read_text(encoding="utf-8"))
    saved = results.get("validation")
    if not saved:
        raise SystemExit("This is not a v2 model: its results.json has no validation scores.")
    scores = score(args.model, frame["text"])
    now = report(frame, scores, saved["cutoffs"])["caught"]["average"]
    if abs(now - saved["caught"]["average"]) > 0.01:
        raise SystemExit(f"This model caught {saved['caught']['average']:.1%} when it was trained, but {now:.1%} here. The model and val.parquet do not belong together.")

    cutoffs, strict = saved["cutoffs"], args.model / "strict_cutoffs.json"
    if strict.is_file():
        cutoffs = strict_cutoffs(json.loads(strict.read_text(encoding="utf-8")), results["key"])
    if OUTPUT[args.use] not in cutoffs:
        raise SystemExit(f"There is no cut-off for {args.use}. Put strict_cutoffs.json from the current Colab cell beside the model.")
    print("cut-offs:", "the stricter ones" if strict.is_file() else "the older ones from training (no strict_cutoffs.json in this folder)")
    found = mistakes(frame, scores, cutoffs, args.use)
    print(f"{len(found):,} mistakes in {len(frame):,} validation rows, using the model for {args.use}\n")
    for kind, part in summary(frame, found, args.use).groupby("mistake"):
        print(f"{kind}: {part['rows'].sum():,}")
        print(part.drop(columns="mistake").to_string(index=False), "\n")
    if (found["language"] != "English").any():
        print("v2 is judged on English only: the backend never sends it Roman Urdu.\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    found.to_csv(args.output, index=False, encoding="utf-8-sig")
    print(f"every mistake is in {args.output}")


if __name__ == "__main__":
    main()
