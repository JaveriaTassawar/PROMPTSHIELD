"""Tests for Task 105 (learning progress API).

TC-14 ("view learning progress") needs this: progress kept per account,
so it survives a different browser, a cleared cache, or a new device.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.progress import LearningProgress
from app.routers.learning import MODULE_IDS

ACCOUNT = {
    "name": "Jawaria",
    "email": "jawaria@ucp.edu.pk",
    "password": "a-strong-password",
}


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, **overrides) -> str:
    payload = dict(ACCOUNT, **overrides)
    client.post("/api/register", json=payload)
    return client.post(
        "/api/login",
        json={"email": payload["email"], "password": payload["password"]},
    ).json()["access_token"]


@pytest.fixture
def token(client: TestClient) -> str:
    return login(client)


def put(client: TestClient, token: str, module: str, status: str):
    return client.put(
        f"/api/learning-progress/{module}", json={"status": status}, headers=auth(token)
    )


# --- reading -----------------------------------------------------------------


def test_new_account_lists_every_module_as_not_started(
    client: TestClient, token: str
) -> None:
    body = client.get("/api/learning-progress", headers=auth(token)).json()

    assert [m["module"] for m in body["modules"]] == list(MODULE_IDS)
    assert {m["status"] for m in body["modules"]} == {"not_started"}
    assert body["completed"] == 0
    assert body["total"] == 9


def test_reading_does_not_create_rows(
    client: TestClient, token: str, db_session: Session
) -> None:
    """Otherwise "has this user opened the module?" always answers yes."""
    client.get("/api/learning-progress", headers=auth(token))

    assert db_session.query(LearningProgress).count() == 0


def test_unauthenticated_is_401(client: TestClient) -> None:
    assert client.get("/api/learning-progress").status_code == 401
    assert client.put(
        "/api/learning-progress/safe-prompting", json={"status": "completed"}
    ).status_code == 401


# --- writing -----------------------------------------------------------------


def test_completing_a_module_is_counted(client: TestClient, token: str) -> None:
    response = put(client, token, "persona-hijacking", "completed")

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["completedAt"] is not None

    body = client.get("/api/learning-progress", headers=auth(token)).json()
    assert body["completed"] == 1


def test_progress_survives_a_new_session(client: TestClient, token: str) -> None:
    """The point of the API: a fresh login -- another browser -- sees it."""
    put(client, token, "safe-prompting", "completed")
    again = client.post(
        "/api/login",
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]},
    ).json()["access_token"]

    body = client.get("/api/learning-progress", headers=auth(again)).json()
    assert body["modules"][0]["module"] == "safe-prompting"
    assert body["modules"][0]["status"] == "completed"


def test_repeat_updates_keep_one_row(
    client: TestClient, token: str, db_session: Session
) -> None:
    for status in ("in_progress", "completed", "completed", "in_progress"):
        assert put(client, token, "role-override", status).status_code == 200

    assert db_session.query(LearningProgress).count() == 1


def test_reopening_a_completed_module_clears_the_completion_time(
    client: TestClient, token: str
) -> None:
    """The model's CHECK forbids in_progress with a completed_at."""
    put(client, token, "document-embedding", "completed")

    body = put(client, token, "document-embedding", "in_progress").json()

    assert body["status"] == "in_progress"
    assert body["completedAt"] is None


def test_completing_twice_keeps_the_first_completion_time(
    client: TestClient, token: str
) -> None:
    first = put(client, token, "policy-evasion", "completed").json()["completedAt"]
    second = put(client, token, "policy-evasion", "completed").json()["completedAt"]

    assert first == second


def test_timestamps_are_marked_utc(client: TestClient, token: str) -> None:
    """Without an offset the browser reads a UTC time as local -- the
    same bug the dashboard had (Task 89)."""
    body = put(client, token, "safe-prompting", "completed").json()

    for field in ("startedAt", "completedAt"):
        parsed = datetime.fromisoformat(body[field])
        assert parsed.utcoffset() is not None, field
        assert parsed.utcoffset().total_seconds() == 0, field

    # And completion is not before the start (both are UTC).
    assert datetime.fromisoformat(body["completedAt"]) >= datetime.fromisoformat(
        body["startedAt"]
    )


def test_unknown_module_is_404_and_writes_nothing(
    client: TestClient, token: str, db_session: Session
) -> None:
    assert put(client, token, "made-up-module", "completed").status_code == 404
    assert db_session.query(LearningProgress).count() == 0


def test_unknown_status_is_400(client: TestClient, token: str) -> None:
    assert put(client, token, "safe-prompting", "done").status_code == 400


def test_progress_is_per_user(client: TestClient, token: str) -> None:
    put(client, token, "safe-prompting", "completed")
    other = login(client, email="faiqa@ucp.edu.pk")

    body = client.get("/api/learning-progress", headers=auth(other)).json()

    assert body["completed"] == 0


def test_no_user_id_parameter_exists(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for path, operations in paths.items():
        if path.startswith("/api/learning-progress"):
            for operation in operations.values():
                names = {p["name"] for p in operation.get("parameters", [])}
                assert "user_id" not in names


# --- the frontend contract -----------------------------------------------------


def test_module_ids_match_the_frontend() -> None:
    """learningModules.js builds ids as 'safe-prompting' plus each sub-type
    lower-cased with hyphens. Checks the frontend still does that, and that
    both sides name the same sub-types."""
    root = Path(__file__).resolve().parents[2] / "frontend" / "src" / "config"
    modules = root / "learningModules.js"
    detection = root / "detection.js"
    if not modules.is_file() or not detection.is_file():
        pytest.skip("frontend not present in this checkout")

    source = modules.read_text(encoding="utf-8")
    assert "id: 'safe-prompting'" in source
    assert "subtype.toLowerCase().replaceAll(' ', '-')" in source

    from app.models.subtype import SUBTYPE_NAMES

    taxonomy = detection.read_text(encoding="utf-8")
    for name in SUBTYPE_NAMES:
        assert f"'{name}'" in taxonomy, f"frontend taxonomy is missing {name!r}"
    assert len(MODULE_IDS) == 1 + len(SUBTYPE_NAMES)
    assert all(re.fullmatch(r"[a-z-]+", m) for m in MODULE_IDS)
