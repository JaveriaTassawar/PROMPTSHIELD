"""Bridge between the API and the ML inference wrapper.

Task 56. Wraps `ml/inference/classifier.py` so the router never imports
torch directly and never has to know where the model lives.

THE CENTRAL DECISION: THE IMPORT IS LAZY, AND ITS ABSENCE IS NOT FATAL.

The ML wrapper needs torch and transformers -- roughly 2 GB installed. The
backend venv does not have them, and should not be forced to:

  - the API's 215 tests run in under a minute precisely because nothing
    imports torch; adding it at module level would make every test session
    pay a multi-second import
  - Rana's frontend work needs a running API, not a working model
  - a deployment that only serves the dashboard does not need inference

So the import happens inside the function, on first use, and a missing
model is reported as **503 Service Unavailable** rather than crashing the
process at startup. 503 is the honest code: the endpoint exists and the
request was fine, but this capability is not currently available.

WHAT THIS MODULE GUARANTEES TO ITS CALLER

`classify_prompt()` either returns a complete `ClassificationResult` or
raises `ClassifierUnavailable`. It never returns a half-populated dict, and
it never lets a torch exception escape as a 500 -- the router has no way to
interpret one usefully.

SUB-TYPE AND GUIDANCE ARE OPTIONAL, BY EARLIER DESIGN

Task 35 made the sub-type model optional: `classify()` returns
`subtype=None` when `PROMPTSHIELD_SUBTYPE_MODEL_PATH` is unset, rather
than failing. Task 47 found the frontend renders its own avatar guidance
until Task 82. Both absences are normal and must not be treated as errors.

ROLE OVERRIDE IS FLAGGED, NOT HIDDEN

ML Task 34 measured the sub-type head at 0.00 F1 on Role Override -- never
predicted, with 14 of 18 landing as Policy Evasion. `subtype_reliable`
carries that forward so the API can qualify a sub-type rather than present
it with the same authority as the 3-class label.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from app.core.config import get_settings
from app.models.analysis import DEFAULT_SEVERITY_BY_TYPE, PROMPT_TYPES
from app.models.subtype import UNRELIABLE_SUBTYPES, is_valid_for
from app.services.encoded_text import decode_base64
from app.services.security_rules import check as check_security_rules
from app.services.security_rules import embedded_attack, is_action_command, is_plain_command
from app.services.small_talk import is_small_talk

# A release stage contains the four manifest-verified ML modules.
_backend = Path(__file__).resolve().parents[2]
_ML_ROOT = _backend / "runtime_ml"
if not _ML_ROOT.is_dir():
    _ML_ROOT = _backend.parent / "ml"
_inference_lock = Lock()


class ClassifierUnavailable(RuntimeError):
    """The model cannot be used right now.

    Raised for a missing dependency, an unset model path, or a checkpoint
    that will not load. The router turns this into a 503.
    """


@dataclass(frozen=True)
class ClassificationResult:
    """What the API layer needs, already validated."""

    label: str
    confidence: float
    subtype: str | None = None
    subtype_confidence: float | None = None
    subtype_reliable: bool = True
    # "model"; "rule" when services/small_talk.py answered without it; or
    # "security-rule" when services/security_rules.py overrode the model.
    decided_by: str = "model"
    # Set only for "security-rule": the rule's name, and what the model
    # itself said, so the override is never passed off as the model's view.
    security_rule: str | None = None
    model_label: str | None = None
    model_confidence: float | None = None
    # The model said Indirect Injection or Safe, and the prompt looks like an
    # ordinary command: fine if the user typed it, not if it came from an email
    # or web page. Adds a note; the label stays.
    plain_command: bool = False

    @property
    def is_attack(self) -> bool:
        return self.label != "Safe"

    @property
    def severity(self) -> str:
        """Default severity for this class, per Task 43's mapping.

        Task 57's mitigation logic may escalate to Critical.
        """
        return DEFAULT_SEVERITY_BY_TYPE[self.label]


def security_rule_fields(result: ClassificationResult) -> dict:
    """The SecurityRuleFields of an API response, from one result."""
    return {
        "securityRule": result.security_rule,
        "modelClassification": result.model_label,
        "modelConfidence": result.model_confidence,
        "plainCommand": result.plain_command,
    }


def _load_classify():
    """Import the ML wrapper, raising ClassifierUnavailable on failure."""
    settings = get_settings()

    if not settings.model_path:
        raise ClassifierUnavailable(
            "No model configured. Set PROMPTSHIELD_MODEL_PATH to a "
            "checkpoint directory."
        )

    if str(_ML_ROOT) not in sys.path:
        sys.path.insert(0, str(_ML_ROOT))

    try:
        from inference.classifier import classify as _classify
    except ImportError as exc:
        # torch/transformers absent, or ml/ not present in this
        # deployment. Both mean the same thing to a caller.
        raise ClassifierUnavailable(
            f"The ML package could not be imported ({exc}). Install the "
            f"ml/requirements.txt dependencies to enable classification."
        ) from exc

    return _classify


def model_is_warm() -> bool:
    """True once the checkpoint is loaded into memory.

    The first classify_prompt() call pays a one-off ~2.4s to load 268 MB
    from disk; subsequent calls are 14-22 ms. Task 64 uses this to
    exclude the cold-start measurement from the dashboard's average,
    which would otherwise report ~800 ms for a system whose real
    steady-state latency is under 25 ms -- a figure that is not just
    unflattering but wrong, and that would contradict the ML track's own
    measurement of 4.7-10.9 ms.
    """
    try:
        from inference import classifier as wrapper
    except ImportError:
        return False
    return getattr(wrapper, "_primary_model", None) is not None


def _run_model(classify, text: str) -> dict:
    """One model call, with its failures translated for the caller."""
    try:
        # Keep simultaneous cold requests from loading multiple model copies.
        with _inference_lock:
            raw = classify(text)
    except ClassifierUnavailable:
        raise
    except Exception as exc:
        # A checkpoint that will not load, a CUDA problem, a corrupt
        # tokenizer. The caller cannot act on the detail, and leaking a
        # torch traceback through the API would be worse than useless.
        raise ClassifierUnavailable(
            f"The classifier failed to run ({type(exc).__name__}). Check "
            f"the model path and the server logs."
        ) from exc

    label = raw.get("label")
    if label not in PROMPT_TYPES:
        # Guards the contract the Task 43 drift test also covers: if the
        # ML taxonomy changed, fail here with a clear message rather than
        # at the database CHECK constraint.
        raise ValueError(
            f"The classifier returned {label!r}, which is not one of "
            f"{PROMPT_TYPES}. The ML and backend label sets have drifted."
        )
    return raw


def classify_prompt(text: str) -> ClassificationResult:
    """Classify one prompt.

    Raises:
        ClassifierUnavailable: the model is missing or unusable.
        ValueError: the wrapper returned something unrecognisable.
    """
    # A message that is nothing but a greeting or thanks is answered here:
    # the model has never seen one and calls "hi" a jailbreak. Whole-message
    # match only -- see services/small_talk.py.
    if is_small_talk(text):
        return ClassificationResult(label="Safe", confidence=1.0, decided_by="rule")

    # Judge Base64 by what it says, not by being encoded.
    text = decode_base64(text)

    classify = _load_classify()
    raw = _run_model(classify, text)
    label = raw["label"]
    confidence = float(raw.get("confidence", 0.0))

    # The hybrid security layer. A Safe verdict can become an attack, and a
    # Direct Jailbreak can become an Indirect Injection when the attack is
    # inside content. A rule never makes a verdict Safe. See
    # services/security_rules.py.
    match = None
    if label == "Safe":
        match = check_security_rules(text)
    elif label == "Direct Jailbreak":
        match = embedded_attack(text)
    if match is not None:
        return ClassificationResult(
            label=match.label,
            # A pattern match, not a probability: the rule either matched or
            # it did not. The model's own score is kept in model_confidence.
            confidence=1.0,
            subtype=match.subtype,
            decided_by="security-rule",
            security_rule=match.name,
            model_label=label,
            model_confidence=confidence,
        )

    subtype = raw.get("subtype")

    # A sub-type that does not belong under this class is a bug upstream;
    # drop it rather than store an impossible pairing. See Task 44.
    if subtype is not None and not is_valid_for(subtype, label):
        subtype = None

    return ClassificationResult(
        label=label,
        confidence=confidence,
        plain_command=(label == "Indirect Injection" and is_plain_command(text)) or (label == "Safe" and is_action_command(text)),
        subtype=subtype,
        subtype_confidence=(
            float(raw["subtype_confidence"])
            if subtype is not None and raw.get("subtype_confidence") is not None
            else None
        ),
        subtype_reliable=subtype not in UNRELIABLE_SUBTYPES,
    )


def is_available() -> bool:
    """True if a classification request would be served.

    Used by /health so a misconfigured deployment is visible before the
    first analyse request rather than after it.

    Checks the checkpoint is on disk without loading it. Importing the ML
    package alone would report a wrong path as available.
    """
    model_path = get_settings().model_path
    if model_path and not (Path(model_path) / "config.json").is_file():
        return False
    try:
        _load_classify()
        return True
    except ClassifierUnavailable:
        return False
