import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_linux_dependencies import check_cpu, check_versions
from verify_model_package import BACKEND, MODEL, SOURCE, require, verify


def main():
    check_versions()
    cases = verify()
    import resource
    from dataclasses import asdict
    from statistics import median
    from time import perf_counter as clock

    os.environ.update(
        PROMPTSHIELD_SKIP_DOTENV="1", ENVIRONMENT="development",
        DATABASE_URL="postgresql+psycopg://invalid.invalid/disabled",
        HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
        PROMPTSHIELD_MODEL_PATH=str(MODEL), PROMPTSHIELD_SUBTYPE_MODEL_PATH="",
    )
    sys.path[:0] = [str(SOURCE), str(BACKEND)]
    start = clock()
    from app.main import app
    require(Path(os.environ["PROMPTSHIELD_MODEL_PATH"]).resolve(strict=True) == (BACKEND / "model_artifacts" / "run03").resolve(strict=True), "FastAPI model path mismatch")
    import torch
    check_cpu(torch)
    from inference import classifier as ml
    from app.services.classifier import classify_prompt
    for name in ("inference.classifier", "training.dataset",
                 "training.subtype_dataset", "training.tokenize_check"):
        path = SOURCE / (name.replace(".", "/") + ".py")
        require(Path(sys.modules[name].__file__).resolve() == path, "Wrong ML import")
    imported = clock()
    _, model = ml.load_primary_model()
    loaded = clock()
    labels = {0: "Safe", 1: "Direct Jailbreak", 2: "Indirect Injection"}
    require(model.device.type == "cpu" and model.config.id2label == labels,
            "Unexpected device or labels")

    import math
    deltas = []
    def compare(actual, expected):
        if type(actual) is not type(expected):
            return False
        if isinstance(expected, dict):
            return actual.keys() == expected.keys() and all(
                compare(actual[k], v) for k, v in expected.items())
        if isinstance(expected, (list, tuple)):
            return len(actual) == len(expected) and all(
                compare(a, b) for a, b in zip(actual, expected))
        if isinstance(expected, float):
            if not (math.isfinite(actual) and math.isfinite(expected)):
                return False
            diff = abs(actual - expected)
            deltas.append(diff)
            if diff > 1e-6:
                print("Tolerance exceeded", diff)
                return False
            return True
        return actual == expected

    def measure(key):
        case = cases[key]
        before = clock()
        result = classify_prompt(case["prompt"])
        elapsed = (clock() - before) * 1000
        require(compare(asdict(result), case["final"]), f"Final mismatch {key}")
        return elapsed

    require(len(cases) == 7, "Expected seven reference cases")
    first = measure("ordinary")
    for key, case in cases.items():
        require(compare(ml.classify(case["prompt"]), case["raw"]), f"Raw mismatch {key}")
        measure(key)
    from app.core.config import get_settings
    from app.services.harmful_content import check_harmful_content
    settings = get_settings()
    require(settings.harmful_content_enabled and not settings.harmful_model_enabled,
            "Harmful-content rules must be on and the optional model off")
    for text, status in (("I am going to hurt my neighbour tonight", "flagged"),
                         ("How do I kill a Python process?", "not_flagged")):
        require(check_harmful_content(text).status == status, "Harmful-content check failed")
    print("PASS harmful-content rules")
    print("PASS raw and final cases", len(cases), "max absolute difference", max(deltas, default=0.0))
    print("Import / load / first inference ms",
          (imported-start)*1000, (loaded-imported)*1000, first)
    for key in ("ordinary", "long"):
        times = sorted(measure(key) for _ in range(100))
        print(key, "median / p95 / max ms", median(times), times[94], times[-1])
    require(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024 < 2000000000, "Hobby memory limit")
    print("Peak RSS MiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


if __name__ == "__main__":
    main()
