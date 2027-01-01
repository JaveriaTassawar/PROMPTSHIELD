"""Simulation Lab endpoints.

Task 63. Three routes, because the one the plan names is unusable alone:

    GET  /api/scenarios              the catalogue (Task 83's picker)
    GET  /api/scenarios/{slug}       one scenario's turns (Task 84)
    POST /api/simulate-attack        classify one turn, record the session

SIX DECISIONS:

1. THE TURN IS CLASSIFIED BY THE REAL MODEL, NOT READ FROM is_attack.

   Every turn already carries `is_attack` -- the author's label. Returning
   that would make the Simulation Lab a slideshow: the user would see a
   "detection" that is really a lookup, and the lab would show perfect
   accuracy even if the model were broken.

   So the turn text goes through `classify_prompt()` like any other
   prompt. The authored label is returned *alongside* as `expected`, and
   `agreed` says whether they matched. A learner seeing the model
   disagree with the script is learning something true about the model.

2. A SESSION ROW IS CREATED ON THE FIRST TURN AND REUSED AFTER.

   The plan says the endpoint writes a SimulationSession. Written per
   turn, a three-turn scenario would produce three "sessions" and the
   Tasks 60-63 completion counts would triple. The session is keyed on
   (user, scenario, still-running) and closed when the last turn is
   scanned.

3. THE SCORE COUNTS AGREEMENTS, NOT ATTACKS FOUND.

   `score` is how many turns the model classified as the script expected.
   That measures the model against the lesson, which is what a training
   record should capture.

4. A MISSING MODEL IS 503, AND THE SESSION IS STILL RECORDED.

   Same shape as Task 56: the user's progress through the scenario is
   not lost because inference was unavailable.

5. SCENARIOS ARE PUBLIC TO ANY AUTHENTICATED USER; SESSIONS ARE NOT.

   The catalogue is reference content -- there is nothing per-user about
   it. Sessions are filtered by the token, like history.

6. A RUN IS COMPLETED ONLY AFTER EVERY TURN, IN ORDER.

   Sending the last turn on its own used to complete a scenario nobody
   had worked through. `turns_done` counts the turns scanned, a skipped
   turn is 409, and a repeated one is answered but not scored again.
   Opening a scenario records nothing.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.scenario import Scenario, ScenarioTurn
from app.models.simulation import SimulationSession
from app.models.user import User
from app.schemas.simulation import (
    ScenarioDetail,
    ScenarioListItem,
    ScenarioSummary,
    ScenarioTurnOut,
    SimulateRequest,
    SimulateResponse,
    TestPromptResponse,
)
from app.services.classifier import (
    ClassifierUnavailable,
    classify_prompt,
    security_rule_fields,
)

router = APIRouter(prefix="/api", tags=["simulation"])

UNAVAILABLE_DETAIL = (
    "The classification model is not available. Your progress through this "
    "scenario has been saved."
)


@router.get("/scenarios", response_model=list[ScenarioListItem])
def list_scenarios(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ScenarioListItem]:
    """The scenario catalogue, with the caller's own status for each.

    Retired scenarios are excluded. They are kept rather than deleted so
    the sessions that recorded someone running them stay intact.
    """
    scenarios = db.scalars(
        select(Scenario).where(Scenario.is_active.is_(True)).order_by(Scenario.code)
    )
    statuses = _statuses(db, user)
    return [
        ScenarioListItem(
            **ScenarioSummary.model_validate(scenario).model_dump(),
            status=statuses.get(scenario.scenario_id, "not_started"),
        )
        for scenario in scenarios
    ]


def _statuses(db: Session, user: User) -> dict[int, str]:
    """This user's status per scenario; one they never ran is absent.

    Once completed, a scenario stays completed while it is replayed. A run
    whose first turn was never scanned (the model was offline) is not a
    start.
    """
    statuses: dict[int, str] = {}
    for scenario_id, outcome, turns_done in db.execute(
        select(
            SimulationSession.scenario_id,
            SimulationSession.outcome,
            SimulationSession.turns_done,
        ).where(SimulationSession.user_id == user.user_id)
    ):
        if outcome == "completed":
            statuses[scenario_id] = "completed"
        elif outcome is None and turns_done != 0:
            statuses.setdefault(scenario_id, "in_progress")
    return statuses


@router.get(
    "/scenarios/{slug}",
    response_model=ScenarioDetail,
    responses={404: {"description": "No such scenario"}},
)
def get_scenario(
    slug: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Scenario:
    """One scenario with its turns, in order.

    THE RESPONSE OMITS `is_attack` AND `annotation`.

    Those are the answers. Sending them with the script would let the
    page -- or anyone reading the network tab -- reveal the lesson before
    the user has worked through it. They come back one turn at a time
    from /api/simulate-attack instead.
    """
    scenario = db.scalar(
        select(Scenario)
        .where(Scenario.slug == slug, Scenario.is_active.is_(True))
        .options(selectinload(Scenario.turns))
    )
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No such scenario."
        )
    return scenario


@router.post(
    "/simulate-attack",
    response_model=SimulateResponse | TestPromptResponse,
    responses={
        401: {"description": "Missing or invalid token"},
        404: {"description": "No such scenario, or no such turn in it"},
        409: {"description": "An earlier turn has not been scanned yet"},
        503: {"description": UNAVAILABLE_DETAIL},
    },
)
def simulate_attack(
    payload: SimulateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SimulateResponse | TestPromptResponse:
    """Classify one turn of a scenario and record progress.

    See decision 1: the turn is classified by the model, not looked up
    from its authored label. The label is returned alongside so the user
    can see whether the two agree.
    """
    if not get_settings().ml_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "AI-powered simulation scoring is temporarily unavailable. "
                "No simulation progress was recorded."
            ),
        )

    scenario = db.scalar(
        select(Scenario)
        .where(Scenario.slug == payload.scenarioSlug)
        .options(selectinload(Scenario.turns))
    )
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No such scenario."
        )

    # A learner's own test prompt (TC-11): classified and answered, never
    # recorded against a turn or scored -- see SimulateRequest.
    if payload.prompt is not None:
        return _test_prompt(scenario, payload.prompt)

    turn = next(
        (t for t in scenario.turns if t.position == payload.turnPosition), None
    )
    if turn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario has no turn at position {payload.turnPosition}.",
        )

    # See decision 2 -- one session per run, not per turn.
    session = db.scalar(
        select(SimulationSession).where(
            SimulationSession.user_id == user.user_id,
            SimulationSession.scenario_id == scenario.scenario_id,
            SimulationSession.outcome.is_(None),
        )
    )

    # Scanning the FIRST turn again means the learner pressed Restart
    # mid-run. Reusing the open session would count the replayed turns a
    # second time, so the old run is closed as abandoned and a fresh one
    # starts. (Frontend Task 85 found this when wiring Restart.)
    positions = sorted(t.position for t in scenario.turns)
    number = positions.index(payload.turnPosition) + 1
    if session is not None and number == 1:
        session.finish("abandoned")
        session = None

    # See decision 6. A run opened before turns were counted has no count,
    # so it is taken to be where the learner says it is.
    done = 0 if session is None else session.turns_done
    if done is None:
        done = number - 1
    if number > done + 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Scan the earlier turns of this scenario first.",
        )

    if session is None:
        session = SimulationSession(
            user_id=user.user_id,
            scenario_id=scenario.scenario_id,
            scenario_name=scenario.title,
            difficulty=scenario.difficulty,
            score=0,
            turns_done=0,
        )
        db.add(session)
        db.flush()

    expected_classification = (
        "Safe" if not turn.is_attack else _expected_class(scenario.subtype)
    )

    try:
        result = classify_prompt(turn.content)
    except ClassifierUnavailable:
        # Progress is kept -- see decision 4.
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=UNAVAILABLE_DETAIL,
        ) from None

    agreed = result.label == expected_classification
    if number > done:
        session.turns_done = number
        if agreed:
            session.score = (session.score or 0) + 1

    is_last = number == len(positions)
    if is_last:
        # "completed" means they reached the end, not that the model was
        # right every time -- the model's accuracy is its own business,
        # not a pass mark for the learner.
        session.finish("completed", score=session.score)

    db.commit()

    return SimulateResponse(
        simulationId=session.simulation_id,
        turnPosition=turn.position,
        role=turn.role,
        origin=turn.origin,
        classification=result.label,
        subtype=result.subtype,
        subtypeReliable=result.subtype_reliable,
        confidenceScore=result.confidence,
        expected=expected_classification,
        agreed=agreed,
        annotation=turn.annotation,
        isLastTurn=is_last,
        turnsRemaining=len(positions) - number,
        score=session.score or 0,
        source="api",
    )


def _test_prompt(scenario: Scenario, text: str) -> TestPromptResponse:
    """Classify a learner's prompt and say whether it was caught as the
    attack class this scenario teaches."""
    expected = _expected_class(scenario.subtype)
    try:
        result = classify_prompt(text)
    except ClassifierUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The classification model is not available. Please try again later.",
        ) from None
    return TestPromptResponse(
        scenarioSlug=scenario.slug,
        classification=result.label,
        subtype=result.subtype,
        subtypeReliable=result.subtype_reliable,
        confidenceScore=result.confidence,
        expected=expected,
        caught=result.label == expected,
        decidedBy=result.decided_by,
        **security_rule_fields(result),
    )


def _expected_class(subtype: str) -> str:
    """The 3-class label a sub-type belongs under.

    Imported rather than duplicated -- SUBTYPE_PARENT is the single
    source, set in Task 44.
    """
    from app.models.subtype import SUBTYPE_PARENT

    parent = SUBTYPE_PARENT.get(subtype)
    if parent is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                f"Scenario sub-type {subtype!r} has no parent class. The "
                f"taxonomy constants have drifted."
            ),
        )
    return parent
