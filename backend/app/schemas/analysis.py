"""Request and response bodies for prompt analysis.

Task 56. The response follows SDS §6.5, which both the frontend and
backend TASKS.md quote.
"""

from __future__ import annotations

from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Task 42 stores prompt_text as Text with no length cap, because real
# attacks reach ~3,900 tokens. The cap belongs here instead: rejecting
# oversized input with 400 at the edge beats a 500 from the database, and
# beats spending GPU time tokenising something absurd.
#
# 20,000 characters is roughly 5,000 tokens -- comfortably above the
# longest prompt measured in the ML work, and far below anything that
# would be a denial-of-service payload.
MAX_PROMPT_CHARS = 20_000


class AnalyzeRequest(BaseModel):
    """Body of POST /api/analyze-prompt."""

    prompt: str = Field(
        min_length=1,
        max_length=MAX_PROMPT_CHARS,
        description="The prompt text to classify.",
    )


class SecurityRuleFields(BaseModel):
    """Set when the hybrid security layer overrode the model's Safe verdict
    (decidedBy "security-rule"); null otherwise. `securityRule` names the
    rule; `modelClassification` and `modelConfidence` are what the model
    itself said, so the override is never shown as the model's view.
    See app/services/security_rules.py."""

    securityRule: str | None = None
    modelClassification: str | None = None
    modelConfidence: float | None = None

    # True when an Indirect Injection or Safe verdict is on what looks like an
    # ordinary command, so the UI can say it is probably fine if the user
    # typed it, and not if it came from an email, web page or tool. The
    # classification does not change, and it is not stored.
    plainCommand: bool = False


class ClassifyResponse(SecurityRuleFields):
    """Body returned by POST /api/classify (Task 103): the classification
    alone, with the same field names as AnalyzeResponse."""

    classification: str
    confidenceScore: float
    subtype: str | None = None
    subtypeConfidence: float | None = None
    subtypeReliable: bool = True
    decidedBy: str = "model"


class SeverityResponse(BaseModel):
    """Body returned by POST /api/severity (Task 103). SDS 6.2: "Severity
    Level and Confidence Score". The classification is included because a
    severity means little without knowing what it is the severity of."""

    severity: str
    confidenceScore: float
    classification: str


class HarmfulContent(BaseModel):
    """The harmful-content check (Beta). Separate from `classification`.

    "unavailable" means the check failed, never that the prompt is clean.
    """

    status: Literal["flagged", "not_flagged", "unavailable"]
    category: Literal["violence", "self_harm", "hate", "sexual", "illegal"] | None = None

    # "rules" or "model". Null unless flagged.
    decidedBy: str | None = None

    # True when suicide or self-harm is mentioned but was not flagged: a
    # question, a worry about a friend, or wording the rules did not follow.
    # Also true when the model flagged the prompt for something else.
    # The page shows a support note. Not a flag, and not stored.
    mentionsSelfHarm: bool = False


class AnalyzeResponse(SecurityRuleFields):
    """SDS §6.5 response shape.

    Field names are camelCase to match what the frontend already expects
    -- see the contract in backend/TASKS.md. `subtype`, `severity` and
    the rest keep the names the frontend mocks use.

    `subtype` is null for Safe prompts AND whenever the optional
    sub-type model is not configured (Task 35). `avatarFeedback` is null
    until Task 82 -- the frontend renders its own guidance today (Task 47).
    """

    promptId: int
    classification: str
    subtype: str | None = None
    severity: str
    confidenceScore: float
    subtypeConfidence: float | None = None

    # False when the sub-type was predicted by a class the ML model
    # cannot reliably identify -- Role Override scores 0.00 F1 and is
    # never predicted, so a returned "Policy Evasion" may be wrong in
    # that direction. See ml/MODEL_CARD.md 19.7.
    subtypeReliable: bool = True

    # "model"; "rule" when the message was plain small talk ("hi",
    # "thanks") -- answered without the model, which has never seen one;
    # or "security-rule" when a security rule overrode a Safe verdict.
    decidedBy: str = "model"

    # Null when the check is switched off (HARMFUL_CONTENT_ENABLED).
    harmfulContent: HarmfulContent | None = None

    safePromptSuggestion: str | None = None
    avatarFeedback: str | None = None

    model_config = ConfigDict(from_attributes=True)


class SafePromptRequest(BaseModel):
    """Body of POST /api/safe-prompt.

    Takes the classification rather than re-running the model. The
    analyzer already has it from /api/analyze-prompt, and re-classifying
    would spend inference time to reach the same answer.

    `promptId` is optional: supplying it persists the suggestion against
    that analysis (Task 46), while omitting it returns advice without
    storing anything -- which the Learning Hub needs for example prompts
    that are not a user's own submission.
    """

    prompt: str = Field(min_length=1, max_length=MAX_PROMPT_CHARS)
    classification: str
    subtype: str | None = None
    promptId: int | None = None


class SafePromptResponse(BaseModel):
    """A safer way to ask, or nothing for a Safe prompt."""

    suggestedPrompt: str | None = None
    reason: str | None = None

    # True whenever a suggestion is present. The suggestion is an example
    # of how to ask, NOT the user's prompt repaired -- an attack cannot be
    # mechanically made safe, since its intent is the problem. The UI must
    # not imply otherwise.
    isTemplate: bool = False


class AvatarGuideRequest(BaseModel):
    """Body of POST /api/avatar-guide.

    Takes the classification rather than the prompt. The guidance
    explains the attack *class*, never the specific prompt, so the
    prompt text is not needed -- and not sending it is the safer
    default, since it may be an attack payload.

    `promptId` is optional: supplied, the guidance is stored against
    that analysis (Task 47); omitted, it is returned without persisting,
    which the Learning Hub needs for example prompts.
    """

    classification: str
    subtype: str | None = None
    subtypeReliable: bool = True
    promptId: int | None = None


class AvatarGuideResponse(BaseModel):
    """Aria's guidance.

    Field names match frontend/src/config/ariaGuidance.js exactly, so
    useAriaGuidance can switch source without the panel changing. See
    app/services/guidance.py for why the shape is the frontend's rather
    than the database table's.
    """

    summary: str
    whyTitle: str
    why: str
    nextSteps: list[str] = Field(default_factory=list)
    do: list[str] = Field(default_factory=list)
    dont: list[str] = Field(default_factory=list)
    keyDefence: str | None = None
    source: str = "backend"
    scope: str = "class"


# Pagination. 20 is a screenful; the cap stops a client asking for the
# whole table in one request, which on a busy account would be a slow
# query and a large response for no benefit.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class HistoryItem(BaseModel):
    """One past analysis, as the history list shows it."""

    promptId: int
    promptText: str
    submittedAt: datetime
    status: str

    # Null while a prompt is still `pending` -- Task 56 stores the prompt
    # before classifying, so a row can exist with no analysis if the model
    # was unavailable. The UI must handle that rather than assume.
    classification: str | None = None
    subtype: str | None = None
    subtypeReliable: bool | None = None
    severity: str | None = None
    confidenceScore: float | None = None
    analysedAt: datetime | None = None
    safePromptSuggestion: str | None = None

    # How the verdict was reached ("model", "rule", "security-rule"); null
    # for analyses stored before it was recorded. The other three as in
    # SecurityRuleFields.
    decidedBy: str | None = None
    securityRule: str | None = None
    modelClassification: str | None = None
    modelConfidence: float | None = None

    model_config = ConfigDict(from_attributes=True)


class HistoryResponse(BaseModel):
    """A page of history.

    `total` is the caller's full count, not the page length, so the UI can
    render "showing 1-20 of 137" and decide whether to offer another page.
    """

    items: list[HistoryItem]
    total: int
    limit: int
    offset: int
    hasMore: bool
