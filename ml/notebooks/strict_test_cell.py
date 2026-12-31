# The test rows, ONCE, for one model and one use, with its strict cut-off.
# Paste into a new Colab cell and run it after strict_cutoffs_cell.py, in the
# same session. Decide RUN and USE from the validation results first: after this
# has run, the answer is fixed and a second run only shows the saved result.
RUN, USE = "e5-small_3e-05", "illegal"


def strict_test():
    path = RESULTS / "strict_test.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        print(f"The test was already run, for {saved['run']} and {saved['use']}. This is its saved result.")
        return show(saved["run"], saved)
    if (RESULTS / "test_results.json").exists():
        print("Note: section 5 of the notebook already used these test rows once, with the older cut-offs.")
    chosen = json.loads((RESULTS / "strict_cutoffs.json").read_text(encoding="utf-8"))["runs"][RUN]
    on_validation = chosen[USE]
    if on_validation["cutoff"] is None or not (on_validation["passed"] or (USE == "illegal" and on_validation["keeps_false_alarm_limit"])):
        return print(f"{RUN} is not good enough for {USE} on validation, so the test rows stay unused.")
    test = splits["test"]
    scores = strict_scores(RUN, test["text"])
    if not np.isfinite(scores).all():
        return print("A score is not a number. Nothing was saved.")
    output, cut = USES[USE], on_validation["cutoff"]
    found = measure(test, scores[:, OUTPUTS.index(output)], output, cut)
    saved = found | {"run": RUN, "key": chosen["key"], "use": USE, "cutoff": cut, "decided_by": "validation"}
    path.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    show(RUN, saved)
    print(f"\nSaved to {path}")


strict_test()
