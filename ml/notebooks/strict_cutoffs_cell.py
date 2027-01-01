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
USES = {"all": "harmful", "self_harm": "self_harm", "illegal": "illegal"}  # use: the output that decides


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


def measure(rows, column, output, cut):
    """Caught and false alarms per English source, with this cut-off."""
    english, source, flagged = (rows["language"] == "English").to_numpy(), rows["source"].to_numpy(), column >= cut

    def shares(which):
        return {str(s): float(flagged[which & (source == s)].mean()) for s in np.unique(source[which])}

    caught = shares(english & (rows[output] == 1).to_numpy())
    alarms = shares(english & (rows["harmful"] == 0).to_numpy())
    # Harmful rows of another or an unknown kind, not counted either way.
    other = shares(english & ((rows["harmful"] == 1) & (rows[output] != 1)).to_numpy())
    average, kept = float(np.mean(list(caught.values()))), max(alarms.values()) <= MOST_FALSE_ALARMS
    rounded = [{s: round(v, 4) for s, v in d.items()} for d in (caught, alarms, other)]
    return {
        "caught": round(average, 4), "caught_by_source": rounded[0], "false_alarms": rounded[1], "other_harmful_flagged": rounded[2],
        "keeps_false_alarm_limit": bool(kept), "passed": bool(kept and average >= LEAST_CAUGHT),
    }


def show(name, r):
    mark = "PASS" if r["passed"] else "BETA ONLY" if r["use"] == "illegal" and r["cutoff"] and r["keeps_false_alarm_limit"] else "FAIL"
    cut = "none usable" if r["cutoff"] is None else f"{r['cutoff']:.4f}"
    print(f"\n{mark}  {name}: caught {r['caught']:.1%}, cut-off {cut} (set by {r['decided_by']})")
    for title, key in (("caught:       ", "caught_by_source"), ("false alarms: ", "false_alarms"), ("other harmful:", "other_harmful_flagged")):
        if r[key]:
            print(f"      {title} " + ", ".join(f"{s} {v:.1%}" for s, v in r[key].items()))


def strict_one(val, scores, use):
    """The lowest cut-off that keeps every harmless English source in the limit."""
    output = USES[use]
    column = scores[:, OUTPUTS.index(output)]
    source = val["source"].to_numpy()
    harmless = ((val["language"] == "English") & (val["harmful"] == 0)).to_numpy()
    needed = {}
    for name in np.unique(source[harmless]):
        ordered = np.sort(column[harmless & (source == name)])
        allowed = math.floor(MOST_FALSE_ALARMS * len(ordered))
        needed[str(name)] = float(np.nextafter(ordered[len(ordered) - allowed - 1], np.inf))
    strictest = max(needed, key=needed.get)
    cut = needed[strictest]
    usable = 0 < cut <= 1
    found = measure(val, column, output, cut)
    return found | {"use": use, "cutoff": cut if usable else None, "decided_by": strictest, "passed": usable and found["passed"]}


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
        runs[run] = {"key": trained["key"], **{use: strict_one(val, scores, use) for use in USES}}
        print(f"{run}: done")

    for use, title in (("all", "ALL HARMFUL CONTENT"), ("self_harm", "SELF-HARM ONLY"), ("illegal", "ILLEGAL ONLY")):
        print(f"\n{'=' * 70}\n{title}: at least {LEAST_CAUGHT:.0%} caught, at most {MOST_FALSE_ALARMS:.0%} false alarms in every source")
        ranked = sorted(runs, key=lambda r: -runs[r][use]["caught"])
        for run in ranked:
            show(run, runs[run][use])
        print(f"\nPassed: {', '.join(r for r in ranked if runs[r][use]['passed']) or 'none'}")

    path = RESULTS / "strict_cutoffs.json"
    path.write_text(json.dumps({"rule": {"most_false_alarms_per_source": MOST_FALSE_ALARMS, "least_caught": LEAST_CAUGHT, "rows": "validation, English"}, "runs": runs}, indent=1), encoding="utf-8")
    print(f"\nSaved to {path}")


strict_cutoffs()
