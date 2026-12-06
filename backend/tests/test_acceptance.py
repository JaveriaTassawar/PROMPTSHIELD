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
