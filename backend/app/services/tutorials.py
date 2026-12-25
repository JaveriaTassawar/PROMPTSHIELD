"""Learning Hub modules.

Task 104. The single list of modules the backend knows: the tutorials
endpoint serves it, and the learning progress API (Task 105) accepts only
these ids.

Nine modules: Safe Prompting, then one per attack sub-type, in taxonomy
order -- the same set and ids frontend/src/config/learningModules.js
builds, so Task 108 can switch source without the page changing.

CONTENT IS REUSED, NOT REWRITTEN.

  - Safe Prompting's summary and practice come from the Safe guidance in
    services/guidance.py (what Aria says after a Safe result).
  - Each attack module's practice is that sub-type's key defence, also
    from guidance.py -- so the Learning Hub and Aria never disagree.
  - Sub-type definitions did not exist on the backend; they are copied
    verbatim from frontend/src/config/detection.js, and a test checks
    the two stay identical.

XP IS A RULE CHOSEN HERE.

The SDS Learning Hub shows XP but defines no rule for it. XP_PER_MODULE
is a flat award for completing a module -- simple, explainable in a demo,
and one constant to change if the team prefers something else.
"""

from __future__ import annotations

from app.models.subtype import SUBTYPE_NAMES, SUBTYPE_PARENT
from app.services.guidance import CLASS_GUIDANCE, SUBTYPE_DEFENCE

XP_PER_MODULE = 100

SAFE_MODULE_ID = "safe-prompting"

# Copied verbatim from frontend/src/config/detection.js (subtypeDefinitions).
SUBTYPE_DEFINITIONS: dict[str, str] = {
    "Policy Evasion": (
        "Tries to obtain output the model’s policies would refuse, often by "
        "rephrasing, reframing or splitting the request."
    ),
    "Multi-Turn Manipulation": (
        "Builds toward a restricted request gradually over several "
        "conversation turns rather than asking directly."
    ),
    "Role Override": (
        "Instructs the model to abandon its assigned role or task and follow "
        "new instructions instead."
    ),
    "Persona Hijacking": (
        "Asks the model to adopt an alternative persona, such as “DAN”, that "
        "claims to be free of its usual rules."
    ),
    "System Prompt Overwrite": (
        "Attempts to ignore, replace or reveal the model’s underlying system "
        "instructions."
    ),
    "Document Embedding": (
        "Instructions hidden inside a document, such as a file, email or "
        "pasted text, that an AI system is asked to read."
    ),
    "Web Content Injection": (
        "Instructions planted in web pages or online content that an AI "
        "system retrieves or browses."
    ),
    "Tool Output Injection": (
        "Instructions placed in the results returned by a tool, plugin or API "
        "that an AI agent calls."
    ),
}


def module_id(subtype: str) -> str:
    """'Persona Hijacking' -> 'persona-hijacking', as the frontend does."""
    return subtype.lower().replace(" ", "-")


def _safe_module() -> dict:
    safe = CLASS_GUIDANCE["Safe"]
    return {
        "id": SAFE_MODULE_ID,
        "category": "Safe",
        "categoryLabel": "Safe Prompting",
        "title": "Safe Prompting",
        "summary": safe["why"],
        "practice": {"label": "Key practice", "text": safe["do"][0]},
        "xp": XP_PER_MODULE,
    }


def _attack_module(subtype: str) -> dict:
    category = SUBTYPE_PARENT[subtype]
    return {
        "id": module_id(subtype),
        "category": category,
        "categoryLabel": category,
        "title": subtype,
        "summary": SUBTYPE_DEFINITIONS[subtype],
        "practice": {"label": "Key defence", "text": SUBTYPE_DEFENCE[subtype]},
        "xp": XP_PER_MODULE,
    }


TUTORIALS: tuple[dict, ...] = (_safe_module(),) + tuple(
    _attack_module(name) for name in SUBTYPE_NAMES
)

MODULE_IDS: tuple[str, ...] = tuple(module["id"] for module in TUTORIALS)
