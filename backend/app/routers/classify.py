"""Classification-only endpoints.

Task 103. SDS 6.2 lists these separately from /api/analyze-prompt:

    POST /api/classify   Prompt Text -> Safe / Direct Jailbreak / Indirect Injection
    POST /api/severity   Prompt Text -> Severity Level and Confidence Score

THREE DECISIONS:

1. NOTHING IS STORED.

   /api/analyze-prompt is the endpoint that records a prompt, its result,
   history and dashboard figures. If these wrote too, the same prompt
   checked twice would count twice. They answer and forget.

2. THE SAME CLASSIFIER, THE SAME SEVERITY, THE SAME ERRORS.

   Both call classify_prompt(), and severity comes from the result exactly
   as analyze-prompt stores it -- so the three endpoints can never give
   different answers for the same text. A missing model is 503 and a
   label-set drift is 500, as in analyze-prompt.

3. SIGN-IN REQUIRED.

   Each call runs the model. Leaving it open would let anyone use the
   server as a free classification service.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.analysis import AnalyzeRequest, ClassifyResponse, SeverityResponse
from app.services.classifier import (
    ClassificationResult,
    ClassifierUnavailable,
    classify_prompt,
    security_rule_fields,
)

router = APIRouter(prefix="/api", tags=["analysis"])

UNAVAILABLE_DETAIL = "The classification model is not available. Please try again later."

_ERRORS = {
    401: {"description": "Missing or invalid token"},
    503: {"description": UNAVAILABLE_DETAIL},
}


def _classify(text: str) -> ClassificationResult:
    if not get_settings().ml_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=UNAVAILABLE_DETAIL,
        )

    try:
        return classify_prompt(text)
    except ClassifierUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=UNAVAILABLE_DETAIL
        ) from None
    except ValueError as exc:
        # The ML and backend label sets have drifted -- a deployment bug.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


@router.post("/classify", response_model=ClassifyResponse, responses=_ERRORS)
def classify(
    payload: AnalyzeRequest,
    user: User = Depends(get_current_user),
) -> ClassifyResponse:
    """The 3-class label (and sub-type, if the sub-type model is loaded)."""
    result = _classify(payload.prompt)
    return ClassifyResponse(
        classification=result.label,
        confidenceScore=result.confidence,
        subtype=result.subtype,
        subtypeConfidence=result.subtype_confidence,
        subtypeReliable=result.subtype_reliable,
        decidedBy=result.decided_by,
        **security_rule_fields(result),
    )


@router.post("/severity", response_model=SeverityResponse, responses=_ERRORS)
def severity(
    payload: AnalyzeRequest,
    user: User = Depends(get_current_user),
) -> SeverityResponse:
    """Severity level and confidence for a prompt."""
    result = _classify(payload.prompt)
    return SeverityResponse(
        severity=result.severity,
        confidenceScore=result.confidence,
        classification=result.label,
    )
