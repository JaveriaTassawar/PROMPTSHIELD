"""Tests for Task 102 (POST /api/logout).

Before this, logging out only made the browser forget the token; a copy
kept working until it expired. These check that logout ends the token on
the server, and only that token.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.revoked_token import RevokedToken
from app.models.user import User

ACCOUNT = {
    "name": "Jawaria",
    "email": "jawaria@ucp.edu.pk",
    "password": "a-strong-password",
}


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def sign_in(client: TestClient) -> str:
    client.post("/api/register", json=ACCOUNT)
    return client.post(
        "/api/login",
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]},
    ).json()["access_token"]


def test_logout_succeeds(client: TestClient) -> None:
    token = sign_in(client)

    response = client.post("/api/logout", headers=auth(token))

    assert response.status_code == 200
    assert response.json() == {"detail": "Logged out."}


def test_token_stops_working_after_logout(client: TestClient) -> None:
    """The point: a copied token is useless once its owner logs out."""
    token = sign_in(client)
    assert client.get("/api/profile", headers=auth(token)).status_code == 200

    client.post("/api/logout", headers=auth(token))

    assert client.get("/api/profile", headers=auth(token)).status_code == 401


def test_logging_out_twice_is_401(client: TestClient) -> None:
    token = sign_in(client)
    client.post("/api/logout", headers=auth(token))

    assert client.post("/api/logout", headers=auth(token)).status_code == 401


def test_other_sessions_stay_signed_in(client: TestClient) -> None:
    """Logging out on one device must not sign the user out everywhere."""
    laptop = sign_in(client)
    phone = client.post(
        "/api/login",
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]},
    ).json()["access_token"]

    client.post("/api/logout", headers=auth(laptop))

    assert client.get("/api/profile", headers=auth(phone)).status_code == 200


def test_signing_in_again_works(client: TestClient) -> None:
    token = sign_in(client)
    client.post("/api/logout", headers=auth(token))

    fresh = client.post(
        "/api/login",
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]},
    ).json()["access_token"]

    assert client.get("/api/profile", headers=auth(fresh)).status_code == 200


def test_unauthenticated_logout_is_401(client: TestClient) -> None:
    assert client.post("/api/logout").status_code == 401


def test_every_token_has_a_unique_id() -> None:
    from app.core.tokens import CLAIM_TOKEN_ID, create_access_token, decode_token

    ids = {decode_token(create_access_token(1, "student"))[CLAIM_TOKEN_ID] for _ in range(5)}
    assert len(ids) == 5


def test_a_token_without_an_id_is_refused(
    client: TestClient, db_session: Session
) -> None:
    """Issued before logout existed, it could never be revoked -- so it is
    refused, and the user signs in again for one that can be."""
    from jose import jwt

    from app.core.config import get_settings

    sign_in(client)
    user = db_session.query(User).one()
    settings = get_settings()
    old_style = jwt.encode(
        {"sub": str(user.user_id), "role": user.role, "exp": datetime.now(timezone.utc) + timedelta(minutes=30)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    assert client.get("/api/profile", headers=auth(old_style)).status_code == 401


def test_expired_revocations_are_pruned(
    client: TestClient, db_session: Session
) -> None:
    """An expired token is refused anyway; keeping its row is dead weight."""
    token = sign_in(client)
    user = db_session.query(User).one()
    db_session.add(
        RevokedToken(jti="old", user_id=user.user_id, expires_at=datetime(2000, 1, 1))
    )
    db_session.commit()

    client.post("/api/logout", headers=auth(token))

    jtis = {row.jti for row in db_session.query(RevokedToken)}
    assert "old" not in jtis
    assert len(jtis) == 1


def test_endpoint_is_documented(client: TestClient) -> None:
    assert "/api/logout" in client.get("/openapi.json").json()["paths"]
