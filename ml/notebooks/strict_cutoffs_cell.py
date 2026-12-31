# Stricter cut-offs for every finished model. Paste into one Colab cell after
# training, in the same session. Uses validation rows only, never the test set.
import contextlib, json, math
import joblib
import numpy as np
import torch
from evaluation.harmful_metrics import OUTPUTS, average_precision
from training import train_harmful
from training.train_harmful_baseline import predict as tfidf_predict

MOST_FALSE_ALARMS, LEAST_CAUGHT = 0.10, 0.90
USES = {"all": "harmful", "self_harm": "self_harm"}  # use: the output that decides


def strict_scores(run, texts):
    """Scores of the saved model, in full precision like the backend."""
    folder = RESULTS / "runs" / run
    if run == "tfidf":
        return tfidf_predict(joblib.load(folder / "model.joblib")["bundle"], texts)
    model, tokenizer = train_harmful.load_saved(folder / "model")
    model.to("cuda" if torch.cuda.is_available() else "cpu")
    half_precision, train_harmful._amp = train_harmful._amp, contextlib.nullcontext
    try:
        return train_harmful.predict(model, tokenizer, texts)
    finally:
        train_harmful._amp = half_precision
        del model
        torch.cuda.empty_cache()


def strict_one(val, scores, output):
    """The lowest cut-off that keeps every harmless English source in the limit."""
    column = scores[:, OUTPUTS.index(output)]
    english, source = (val["language"] == "English").to_numpy(), val["source"].to_numpy()
    harmless = english & (val["harmful"] == 0).to_numpy()
    wanted = english & (val[output] == 1).to_numpy()
    needed = {}
    for name in np.unique(source[harmless]):
        ordered = np.sort(column[harmless & (source == name)])
        allowed = math.floor(MOST_FALSE_ALARMS * len(ordered))
        needed[str(name)] = float(np.nextafter(ordered[len(ordered) - allowed - 1], np.inf))
    strictest = max(needed, key=needed.get)
    cut = needed[strictest]
    flagged = column >= cut
    alarms = {str(s): round(float(flagged[harmless & (source == s)].mean()), 4) for s in np.unique(source[harmless])}
    by_source = {str(s): round(float(flagged[wanted & (source == s)].mean()), 4) for s in np.unique(source[wanted])}
    caught = float(np.mean([flagged[wanted & (source == s)].mean() for s in np.unique(source[wanted])]))
    usable = 0 < cut <= 1
    return {
        "cutoff": cut if usable else None, "decided_by": strictest, "caught": round(caught, 4), "caught_by_source": by_source,
        "false_alarms": alarms, "passed": bool(usable and caught >= LEAST_CAUGHT and max(alarms.values()) <= MOST_FALSE_ALARMS),
    }


def strict_cutoffs():
    val, runs = splits["val"], {}
    for run, trained in results.items():
        if not (RESULTS / "runs" / run / "results.json").exists():
            print(f"{run}: not finished, skipped")
            continue
        scores = strict_scores(run, val["text"])
        now, before = average_precision(val, np.nan_to_num(scores[:, OUTPUTS.index("harmful")]), "harmful"), trained["validation"]["average_precision"]["harmful"]
        if not np.isfinite(scores).all() or abs(now - before) > 0.01:  # not the model that was measured
            print(f"{run}: skipped. Its saved model scores AP {now}, but {before} after training.")
            continue
        runs[run] = {"key": trained["key"], **{use: strict_one(val, scores, output) for use, output in USES.items()}}
        print(f"{run}: done")

    for use, title in (("all", "ALL HARMFUL CONTENT"), ("self_harm", "SELF-HARM ONLY")):
        print(f"\n{'=' * 70}\n{title}: at least {LEAST_CAUGHT:.0%} caught, at most {MOST_FALSE_ALARMS:.0%} false alarms in every source")
        ranked = sorted(runs, key=lambda r: -runs[r][use]["caught"])
        for run in ranked:
            r = runs[run][use]
            cut = "none usable" if r["cutoff"] is None else f"{r['cutoff']:.4f}"
            print(f"\n{'PASS' if r['passed'] else 'FAIL'}  {run}: caught {r['caught']:.1%}, cut-off {cut} (set by {r['decided_by']})")
            print("      caught:       " + ", ".join(f"{s} {v:.1%}" for s, v in r["caught_by_source"].items()))
            print("      false alarms: " + ", ".join(f"{s} {v:.1%}" for s, v in r["false_alarms"].items()))
        print(f"\nPassed: {', '.join(r for r in ranked if runs[r][use]['passed']) or 'none'}")

    path = RESULTS / "strict_cutoffs.json"
    path.write_text(json.dumps({"rule": {"most_false_alarms_per_source": MOST_FALSE_ALARMS, "least_caught": LEAST_CAUGHT, "rows": "validation, English"}, "runs": runs}, indent=1), encoding="utf-8")
    print(f"\nSaved to {path}")


strict_cutoffs()
