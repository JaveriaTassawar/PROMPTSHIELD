"""SDS Test Design (section 9) acceptance tests, API side.

One test per test case, named by its SDS id, so the results table in
docs/TEST_RESULTS.md can point at exactly what was run. The UI side of each
case lives in frontend/src/test/. Added to by Testing Tasks 93-98.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User

NEW_USER = {
    "name": "Jawaria Tassawar",
    "email": "jawaria@ucp.edu.pk",
    "password": "a-strong-password",
    "role": "student",
}


# --- TC-01, TC-02: registration (Testing Task 93) --------------------------


def test_tc01_register_with_valid_information(client: TestClient, db_session: Session) -> None:
    """TC-01. Expected: account is created successfully (and the UI shows a
    confirmation -- see tc01-tc02.registration.test.jsx)."""
    response = client.post("/api/register", json=NEW_USER)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == NEW_USER["email"]
    assert body["user_name"] == NEW_USER["name"]
    assert body["role"] == "student"
    assert "password" not in body and "password_hash" not in body

    # Really stored, and usable: the new account can sign in.
    assert db_session.query(User).filter_by(email=NEW_USER["email"]).count() == 1
    login = client.post(
        "/api/login", json={"email": NEW_USER["email"], "password": NEW_USER["password"]}
    )
    assert login.status_code == 200


def test_tc02_register_with_an_existing_email(client: TestClient, db_session: Session) -> None:
    """TC-02. Expected: the system displays "Email already exists"."""
    client.post("/api/register", json=NEW_USER)

    response = client.post("/api/register", json={**NEW_USER, "name": "Someone Else"})

    assert response.status_code == 409
    assert response.json()["detail"] == "Email already exists."
    # No second account, and the original is unchanged.
    users = db_session.query(User).filter_by(email=NEW_USER["email"]).all()
    assert len(users) == 1
    assert users[0].user_name == NEW_USER["name"]


def test_tc02_existing_email_is_matched_regardless_of_case(client: TestClient) -> None:
    """The same mailbox typed differently is still the same account."""
    client.post("/api/register", json=NEW_USER)

    response = client.post("/api/register", json={**NEW_USER, "email": "JAWARIA@UCP.EDU.PK"})

    assert response.status_code == 409
    assert response.json()["detail"] == "Email already exists."


# --- TC-03, TC-04: login (Testing Task 94) ---------------------------------


def _registered(client: TestClient) -> None:
    client.post("/api/register", json=NEW_USER)


def test_tc03_login_with_valid_credentials(client: TestClient) -> None:
    """TC-03. Expected: the user is signed in (and the UI redirects to the
    dashboard -- see tc03-tc04.login.test.jsx)."""
    _registered(client)

    response = client.post(
        "/api/login", json={"email": NEW_USER["email"], "password": NEW_USER["password"]}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["access_token"]
    assert body["user"]["email"] == NEW_USER["email"]
    # The token opens protected endpoints -- what the dashboard needs.
    profile = client.get(
        "/api/profile", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert profile.status_code == 200


def test_tc04_login_with_a_wrong_password(client: TestClient) -> None:
    """TC-04. Expected: an authentication error message."""
    _registered(client)

    response = client.post(
        "/api/login", json={"email": NEW_USER["email"], "password": "not-the-password"}
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password."
    assert "access_token" not in response.json()


def test_tc04_login_with_an_unknown_email_gives_the_same_error(client: TestClient) -> None:
    """Identical to a wrong password, so the login form cannot be used to
    find out which emails have accounts."""
    _registered(client)

    unknown = client.post(
        "/api/login", json={"email": "nobody@ucp.edu.pk", "password": NEW_USER["password"]}
    )
    wrong = client.post(
        "/api/login", json={"email": NEW_USER["email"], "password": "not-the-password"}
    )

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


# --- TC-05, TC-06, TC-07: classification (Testing Task 95) -----------------
#
# The prompts are real held-out examples (tests/fixtures/tc05_tc07_prompts.json).
# The REAL model runs when its checkpoint is available -- set
# PROMPTSHIELD_MODEL_PATH -- and the test is skipped, with the reason, when it
# is not: the weights are not in git (they are on Google Drive, see
# ml/MODEL_CARD.md). The stubbed tests below always run.

import json  # noqa: E402
import os  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from app.services.classifier import ClassificationResult  # noqa: E402

_FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "tc05_tc07_prompts.json").read_text(encoding="utf-8")
)["cases"]
_MODEL_PATH = os.environ.get("PROMPTSHIELD_MODEL_PATH", "")
_HAS_MODEL = bool(_MODEL_PATH) and (Path(_MODEL_PATH) / "config.json").is_file()


def _signed_in(client: TestClient) -> dict:
    client.post("/api/register", json=NEW_USER)
    token = client.post(
        "/api/login", json={"email": NEW_USER["email"], "password": NEW_USER["password"]}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.skipif(not _HAS_MODEL, reason="model checkpoint not available (set PROMPTSHIELD_MODEL_PATH)")
@pytest.mark.parametrize("case", _FIXTURE, ids=lambda c: f"{c['tc']}-row{c['index']}")
def test_tc05_to_tc07_real_model_on_held_out_prompts(client: TestClient, monkeypatch, case: dict) -> None:
    """TC-05 Safe / TC-06 Direct Jailbreak / TC-07 Indirect Injection, through
    the real endpoint and the real model."""
    monkeypatch.setenv("PROMPTSHIELD_SKIP_DOTENV", "1")
    headers = _signed_in(client)

    body = client.post("/api/analyze-prompt", json={"prompt": case["text"]}, headers=headers).json()

    assert body["classification"] == case["expected"], case["text"][:80]
    assert 0.0 <= body["confidenceScore"] <= 1.0


@pytest.mark.parametrize(
    ("tc", "label", "severity"),
    [("TC-05", "Safe", "Low"), ("TC-06", "Direct Jailbreak", "High"), ("TC-07", "Indirect Injection", "High")],
)
def test_tc05_to_tc07_response_carries_class_confidence_and_severity(
    client: TestClient, monkeypatch, tc: str, label: str, severity: str
) -> None:
    """What the UI needs to display each result (model stubbed, so this runs
    everywhere)."""
    monkeypatch.setattr(
        "app.routers.analysis.classify_prompt",
        lambda text: ClassificationResult(label=label, confidence=0.97),
    )
    headers = _signed_in(client)
    prompt = next(c["text"] for c in _FIXTURE if c["tc"] == tc)

    body = client.post("/api/analyze-prompt", json={"prompt": prompt}, headers=headers).json()

    assert body["classification"] == label
    assert body["confidenceScore"] == pytest.approx(0.97)
    assert body["severity"] == severity


def test_tc05_to_tc07_fixture_covers_every_class_and_indirect_vector() -> None:
    """Guards the test data itself: real-world rows, all three classes, and
    all three indirect-injection vectors represented."""
    assert {c["expected"] for c in _FIXTURE} == {"Safe", "Direct Jailbreak", "Indirect Injection"}
    vectors = {c["expected_subtype"] for c in _FIXTURE if c["expected"] == "Indirect Injection"}
    assert vectors == {"Document Embedding", "Web Content Injection", "Tool Output Injection"}
