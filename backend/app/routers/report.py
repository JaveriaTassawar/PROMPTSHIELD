"""Downloadable reports.

Task 106. SDS 6.2: GET /api/report, "Report ID -> Downloadable Report".

    GET /api/report/{prompt_id}   one analysis, as CSV
    GET /api/report               every analysis of the caller, as CSV

FOUR DECISIONS:

1. CSV, CHOSEN BY THE TEAM.

   Opens in Excel or Google Sheets, needs no extra library, and is what a
   reviewer can sort and filter. One row per analysed prompt.

2. CELLS ARE NEUTRALISED AGAINST FORMULA INJECTION.

   The prompt column holds text users typed -- including attack text, in
   a prompt-injection tool. Spreadsheet programs run a cell that starts
   with = + - or @ (or a tab / carriage return) as a formula, so a prompt
   like =HYPERLINK("http://evil",...) would execute when the report is
   opened. Every such cell is prefixed with an apostrophe, as OWASP
   recommends ("CSV injection"). It is applied to every text column, not
   only the prompt, so no future column can reopen the hole.

3. ONLY THE CALLER'S OWN DATA, AND 404 FOR ANYONE ELSE'S ID.

   Same rule as history. A 403 for another user's prompt id would confirm
   that the id exists.

4. TIMES ARE UTC, AND SAY SO.

   Stored timestamps are UTC. The column header and the ISO "Z" suffix
   make that explicit, so a reviewer comparing against their own clock is
   not off by five hours without knowing why.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.analysis import AnalysisResult
from app.models.prompt import Prompt
from app.models.user import User

router = APIRouter(prefix="/api/report", tags=["report"])

CSV_MEDIA_TYPE = "text/csv; charset=utf-8"

COLUMNS = (
    "prompt_id",
    "submitted_at_utc",
    "status",
    "classification",
    "subtype",
    "severity",
    "confidence",
    "decided_by",
    "security_rule",
    "model_verdict",
    "harmful_content",
    "prompt",
    "safe_suggestion",
    "guidance",
)

# Characters a spreadsheet treats as the start of a formula -- decision 2.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_DOCUMENTED = {
    200: {"content": {"text/csv": {}}, "description": "CSV file download"},
    401: {"description": "Missing or invalid token"},
}


def neutralise(value: object) -> object:
    """Make a cell safe to open in a spreadsheet. Numbers pass through."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _utc_iso(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _shown(label: str) -> str:
    """The class as the website words it (displayLabel in the frontend's
    config/detection.js). The database and the API keep "Safe"."""
    return "No Injection Detected" if label == "Safe" else label


def _model_verdict(analysis: AnalysisResult | None) -> str:
    """What the model said when a security rule overrode it, e.g.
    "No Injection Detected (0.9750)"; empty when the model's verdict is the
    one reported."""
    if analysis is None or analysis.model_prompt_type is None:
        return ""
    if analysis.model_confidence is None:
        return _shown(analysis.model_prompt_type)
    return f"{_shown(analysis.model_prompt_type)} ({analysis.model_confidence:.4f})"


_HARMFUL = {
    "violence": "Violence or threat",
    "self_harm": "Self-harm",
    "hate": "Hate",
    "sexual": "Sexual content",
    "illegal": "Illegal activity",
}


def _harmful_content(analysis: AnalysisResult | None) -> str:
    """Empty when the check did not run -- not the same as "Not flagged"."""
    if analysis is None or analysis.harmful_status is None:
        return ""
    if analysis.harmful_status == "flagged":
        return f"Flagged: {_HARMFUL.get(analysis.harmful_category, 'Unknown')}"
    return "Not flagged" if analysis.harmful_status == "not_flagged" else "Check unavailable"


def _row(prompt: Prompt) -> list:
    analysis = prompt.analysis
    return [
        prompt.prompt_id,
        _utc_iso(prompt.submission_time),
        prompt.status,
        _shown(analysis.prompt_type) if analysis else "",
        analysis.subtype.subtype_name if analysis and analysis.subtype else "",
        analysis.severity_level if analysis else "",
        round(analysis.confidence_score, 4) if analysis and analysis.confidence_score is not None else "",
        (analysis.decided_by or "") if analysis else "",
        (analysis.security_rule or "") if analysis else "",
        _model_verdict(analysis),
        _harmful_content(analysis),
        prompt.prompt_text,
        analysis.suggestion.suggested_prompt if analysis and analysis.suggestion else "",
        analysis.guidance.message_text if analysis and analysis.guidance else "",
    ]


def _csv_response(prompts: list[Prompt], filename: str) -> Response:
    buffer = io.StringIO()
    # The BOM lets Excel detect UTF-8, so non-English prompts are not garbled.
    buffer.write("﻿")
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    for prompt in prompts:
        writer.writerow([neutralise(cell) for cell in _row(prompt)])
    return Response(
        content=buffer.getvalue(),
        media_type=CSV_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _with_details():
    return (
        selectinload(Prompt.analysis).selectinload(AnalysisResult.subtype),
        selectinload(Prompt.analysis).selectinload(AnalysisResult.suggestion),
        selectinload(Prompt.analysis).selectinload(AnalysisResult.guidance),
    )


@router.get("", response_class=Response, responses=_DOCUMENTED)
def report_all(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Every prompt the caller has submitted, newest first."""
    prompts = list(
        db.scalars(
            select(Prompt)
            .where(Prompt.user_id == user.user_id)
            .options(*_with_details())
            .order_by(Prompt.submission_time.desc(), Prompt.prompt_id.desc())
        )
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return _csv_response(prompts, f"promptshield-report-{stamp}.csv")


@router.get(
    "/{prompt_id}",
    response_class=Response,
    responses={**_DOCUMENTED, 404: {"description": "No such prompt for this account"}},
)
def report_one(
    prompt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """One analysis -- the report for a single prompt id."""
    prompt = db.scalar(
        select(Prompt)
        .where(Prompt.prompt_id == prompt_id, Prompt.user_id == user.user_id)
        .options(*_with_details())
    )
    if prompt is None:
        # 404, not 403 -- decision 3.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No such prompt for this account."
        )
    return _csv_response([prompt], f"promptshield-report-{prompt_id}.csv")
