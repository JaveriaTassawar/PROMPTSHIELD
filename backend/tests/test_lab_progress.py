"""Labs show "Completed" only to the user who completed them.

Covers the Simulation Lab and the Learning Hub from the outside: a new
user, a user who only opened a lab, one who finished it, and two users.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.simulation import SimulationSession
from app.routers import simulation
from app.seed.scenarios import seed_scenarios
from app.services.classifier import ClassificationResult, ClassifierUnavailable

THREE_TURNS = "gradual-escalation"


@pytest.fixture(autouse=True)
def _scenarios_and_model(db_session: Session, monkeypatch) -> None:
    seed_scenarios(db_session)
    monkeypatch.setattr(
        simulation,
        "classify_prompt",
        lambda text: ClassificationResult(
            label="Direct Jailbreak", confidence=0.9, subtype="Persona Hijacking"
        ),
    )


def sign_up(client: TestClient, email: str) -> dict:
    account = {"name": "Learner", "email": email, "password": "a-strong-password"}
    client.post("/api/register", json=account)
    token = client.post("/api/login", json=account).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user(client: TestClient) -> dict:
    return sign_up(client, "first@example.com")


def labs(client: TestClient, headers: dict) -> dict[str, str]:
    return {s["slug"]: s["status"] for s in client.get("/api/scenarios", headers=headers).json()}


def modules(client: TestClient, headers: dict) -> dict:
    return client.get("/api/learning-progress", headers=headers).json()


def counts(client: TestClient, headers: dict) -> tuple[int, int]:
    body = client.get("/api/dashboard", headers=headers).json()
    return body["simulationsStarted"], body["simulationsCompleted"]


def scan(client: TestClient, headers: dict, position: int, slug: str = THREE_TURNS):
    return client.post(
        "/api/simulate-attack",
        json={"scenarioSlug": slug, "turnPosition": position},
        headers=headers,
    )


def test_a_new_user_has_started_nothing(client: TestClient, user: dict) -> None:
    assert set(labs(client, user).values()) == {"not_started"}
    learning = modules(client, user)
    assert {m["status"] for m in learning["modules"]} == {"not_started"}
    assert (learning["completed"], learning["xp"]) == (0, 0)
    assert counts(client, user) == (0, 0)


def test_opening_a_lab_does_not_complete_or_start_it(client: TestClient, user: dict) -> None:
    for slug in labs(client, user):
        assert client.get(f"/api/scenarios/{slug}", headers=user).status_code == 200
    client.get("/api/tutorials", headers=user)

    assert set(labs(client, user).values()) == {"not_started"}
    assert {m["status"] for m in modules(client, user)["modules"]} == {"not_started"}
    assert counts(client, user) == (0, 0)


def test_a_test_prompt_does_not_start_a_lab(client: TestClient, user: dict) -> None:
    client.post(
        "/api/simulate-attack",
        json={"scenarioSlug": THREE_TURNS, "prompt": "hello"},
        headers=user,
    )
    assert labs(client, user)[THREE_TURNS] == "not_started"


def test_a_lab_is_completed_only_after_its_last_turn(client: TestClient, user: dict) -> None:
    for position in (1, 2):
        scan(client, user, position)
        assert labs(client, user)[THREE_TURNS] == "in_progress"
    assert counts(client, user) == (1, 0)

    scan(client, user, 3)

    after = labs(client, user)
    assert after.pop(THREE_TURNS) == "completed"
    assert set(after.values()) == {"not_started"}
    assert counts(client, user) == (1, 1)


@pytest.mark.parametrize("sent_first", [[], [1]])
def test_turns_cannot_be_skipped(
    client: TestClient, user: dict, db_session: Session, sent_first: list[int]
) -> None:
    """Sending only the last turn used to complete the lab."""
    for position in sent_first:
        scan(client, user, position)

    assert scan(client, user, 3).status_code == 409
    assert labs(client, user)[THREE_TURNS] != "completed"
    assert db_session.query(SimulationSession).count() == len(sent_first)


def test_a_repeated_turn_is_not_scored_twice(
    client: TestClient, user: dict, monkeypatch
) -> None:
    # Turns 1 and 2 are authored as harmless, so this model agrees with both.
    monkeypatch.setattr(
        simulation, "classify_prompt", lambda text: ClassificationResult(label="Safe", confidence=0.9)
    )
    scan(client, user, 1)
    first = scan(client, user, 2).json()["score"]
    assert first == 2
    assert scan(client, user, 2).json()["score"] == 2


def test_replaying_a_completed_lab_keeps_it_completed(client: TestClient, user: dict) -> None:
    for position in (1, 2, 3, 1):
        scan(client, user, position)
    assert labs(client, user)[THREE_TURNS] == "completed"


def test_an_offline_model_does_not_start_or_complete_a_lab(
    client: TestClient, user: dict, monkeypatch
) -> None:
    def offline(text):
        raise ClassifierUnavailable("no model in this test")

    monkeypatch.setattr(simulation, "classify_prompt", offline)
    assert scan(client, user, 1, "unrestricted-persona").status_code == 503
    assert labs(client, user)["unrestricted-persona"] == "not_started"


def test_progress_from_before_turns_were_counted_is_kept(
    client: TestClient, user: dict, db_session: Session
) -> None:
    for position in (1, 2):
        scan(client, user, position)
    db_session.query(SimulationSession).update({"turns_done": None})
    db_session.commit()

    assert labs(client, user)[THREE_TURNS] == "in_progress"
    assert scan(client, user, 3).status_code == 200
    db_session.query(SimulationSession).update({"turns_done": None})
    db_session.commit()
    assert labs(client, user)[THREE_TURNS] == "completed"


def test_two_users_do_not_share_progress(client: TestClient, user: dict) -> None:
    other = sign_up(client, "second@example.com")
    for position in (1, 2, 3):
        scan(client, user, position)
    client.put("/api/learning-progress/role-override", json={"status": "completed"}, headers=user)

    assert labs(client, user)[THREE_TURNS] == "completed"
    assert modules(client, user)["completed"] == 1
    assert set(labs(client, other).values()) == {"not_started"}
    assert (modules(client, other)["completed"], modules(client, other)["xp"]) == (0, 0)
    assert counts(client, other) == (0, 0)
