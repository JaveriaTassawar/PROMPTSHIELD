"""Tests for Task 65 (GET /api/admin/users).

This is the first endpoint that legitimately returns other people's
data, so the tests concentrate on who may call it and what it reveals:

  - a student must get 403, not a list
  - a demoted admin must lose access on the NEXT request, not at token
    expiry -- the reason Task 55 reads the role from the database
  - no password hash may appear, for any user
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User

ACCOUNT = {
    "name": "Jawaria",
    "email": "jawaria@ucp.edu.pk",
    "password": "a-strong-password",
}


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def register_and_login(client: TestClient, **overrides) -> str:
    payload = dict(ACCOUNT, **overrides)
    client.post("/api/register", json=payload)
    return client.post(
        "/api/login",
        json={"email": payload["email"], "password": payload["password"]},
    ).json()["access_token"]


@pytest.fixture
def admin_token(client: TestClient, db_session: Session) -> str:
    """An admin account.

    Granted directly, because registration refuses to self-assign admin
    (the Task 50 fix). That is what a real grant would look like too --
    an administrative action, not a sign-up option.
    """
    token = register_and_login(client)
    db_session.query(User).filter_by(email=ACCOUNT["email"]).one().role = "admin"
    db_session.commit()
    return token


# --- access control --------------------------------------------------------


def test_admin_can_list_users(client: TestClient, admin_token: str) -> None:
    response = client.get("/api/admin/users", headers=auth(admin_token))

    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    assert len(body["users"]) >= 1


def test_student_gets_403(client: TestClient) -> None:
    """Task 65's own requirement."""
    token = register_and_login(client, email="student@ucp.edu.pk")

    response = client.get("/api/admin/users", headers=auth(token))

    assert response.status_code == 403


@pytest.mark.parametrize(
    "role", ["student", "developer", "researcher", "organization"]
)
def test_every_non_admin_role_is_refused(
    client: TestClient, db_session: Session, role: str
) -> None:
    token = register_and_login(client, email=f"{role}@ucp.edu.pk", role=role)

    assert client.get(
        "/api/admin/users", headers=auth(token)
    ).status_code == 403


def test_unauthenticated_is_401_not_403(client: TestClient) -> None:
    """401 means "you did not authenticate"; 403 means "you did, and are
    not allowed". Conflating them tells a caller the wrong thing to fix.
    """
    assert client.get("/api/admin/users").status_code == 401


def test_demotion_takes_effect_on_the_next_request(
    client: TestClient, admin_token: str, db_session: Session
) -> None:
    """THE reason Task 55 reads the role from the database.

    The token carries `role` for clients to read. If the server trusted
    that claim, a demoted admin would keep access to every user's
    record until the token expired -- up to an hour.
    """
    assert client.get(
        "/api/admin/users", headers=auth(admin_token)
    ).status_code == 200

    db_session.query(User).filter_by(email=ACCOUNT["email"]).one().role = "student"
    db_session.commit()

    # Same token.
    assert client.get(
        "/api/admin/users", headers=auth(admin_token)
    ).status_code == 403


def test_a_forged_admin_claim_is_refused(
    client: TestClient, db_session: Session
) -> None:
    """Even a correctly-signed token claiming admin: the signature only
    proves we issued it, not that the claim is true."""
    from app.core.tokens import create_access_token

    client.post("/api/register", json=dict(ACCOUNT, email="liar@ucp.edu.pk"))
    user = db_session.query(User).filter_by(email="liar@ucp.edu.pk").one()
    lying = create_access_token(user.user_id, "admin", session_stamp=user.session_stamp)

    assert client.get("/api/admin/users", headers=auth(lying)).status_code == 403


def test_deactivated_admin_is_refused(
    client: TestClient, admin_token: str, db_session: Session
) -> None:
    """403 from get_current_user, before the role check -- disabling an
    account must take effect immediately."""
    user = db_session.query(User).filter_by(email=ACCOUNT["email"]).one()
    user.is_active = False
    db_session.commit()

    assert client.get(
        "/api/admin/users", headers=auth(admin_token)
    ).status_code == 403


# --- what it reveals -------------------------------------------------------


def test_no_password_hash_for_any_user(
    client: TestClient, admin_token: str
) -> None:
    """UserResponse lists its fields explicitly (Task 50), so a column
    added to User later cannot leak through here."""
    for user in client.get(
        "/api/admin/users", headers=auth(admin_token)
    ).json()["users"]:
        assert "password_hash" not in user
        assert "password" not in user


def test_response_reuses_the_user_model() -> None:
    """Not a second admin-specific model enumerating columns again,
    which would be a second place to get the omission wrong."""
    from app.schemas.admin import AdminUserListResponse
    from app.schemas.auth import UserResponse

    (row,) = AdminUserListResponse.model_fields["users"].annotation.__args__
    assert issubclass(row, UserResponse)


def test_other_users_are_visible_to_an_admin(
    client: TestClient, admin_token: str
) -> None:
    """The point of the endpoint -- and why the gate matters."""
    register_and_login(client, email="faiqa@ucp.edu.pk")
    register_and_login(client, email="rana@ucp.edu.pk")

    emails = {
        u["email"]
        for u in client.get(
            "/api/admin/users", headers=auth(admin_token)
        ).json()["users"]
    }

    assert {"faiqa@ucp.edu.pk", "rana@ucp.edu.pk"} <= emails


# --- pagination and filtering ----------------------------------------------


def test_pagination(client: TestClient, admin_token: str) -> None:
    for index in range(4):
        register_and_login(client, email=f"u{index}@ucp.edu.pk")

    page = client.get(
        "/api/admin/users?limit=2&offset=0", headers=auth(admin_token)
    ).json()

    assert len(page["users"]) == 2
    assert page["total"] >= 5
    assert page["hasMore"] is True


def test_pagination_is_stable_for_same_second_signups(
    client: TestClient, admin_token: str
) -> None:
    """created_at is second-resolution, so ordering by it alone would
    skip or repeat rows between pages -- the same trap as /api/history.
    """
    for index in range(5):
        register_and_login(client, email=f"same{index}@ucp.edu.pk")

    first = client.get(
        "/api/admin/users?limit=3&offset=0", headers=auth(admin_token)
    ).json()
    second = client.get(
        "/api/admin/users?limit=3&offset=3", headers=auth(admin_token)
    ).json()

    ids = [u["user_id"] for u in first["users"] + second["users"]]
    assert len(set(ids)) == len(ids), "a row was skipped or repeated"


def test_oversized_limit_is_rejected(
    client: TestClient, admin_token: str
) -> None:
    assert client.get(
        "/api/admin/users?limit=500", headers=auth(admin_token)
    ).status_code == 400


def test_role_filter(client: TestClient, admin_token: str) -> None:
    register_and_login(client, email="dev@ucp.edu.pk", role="developer")

    body = client.get(
        "/api/admin/users?role=developer", headers=auth(admin_token)
    ).json()

    assert body["total"] == 1
    assert body["users"][0]["role"] == "developer"


def test_unknown_role_filter_is_rejected_not_ignored(
    client: TestClient, admin_token: str
) -> None:
    """A typo must not silently return every user as if filtered."""
    assert client.get(
        "/api/admin/users?role=admn", headers=auth(admin_token)
    ).status_code == 400


def test_active_only_filter(
    client: TestClient, admin_token: str, db_session: Session
) -> None:
    register_and_login(client, email="gone@ucp.edu.pk")
    db_session.query(User).filter_by(email="gone@ucp.edu.pk").one().is_active = False
    db_session.commit()

    everyone = client.get("/api/admin/users", headers=auth(admin_token)).json()
    active = client.get(
        "/api/admin/users?active_only=true", headers=auth(admin_token)
    ).json()

    assert active["total"] == everyone["total"] - 1


def test_endpoint_is_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert "/api/admin/users" in paths
    assert "403" in paths["/api/admin/users"]["get"]["responses"]


# --- python -m app.seed.make_admin -----------------------------------------


def test_make_admin_promotes_an_existing_account(
    client: TestClient, db_session: Session
) -> None:
    """Registration refuses admin, so without this a fresh database has no
    way into the admin panel at all."""
    from app.seed.make_admin import make_admin

    token = register_and_login(client)
    assert client.get("/api/admin/users", headers=auth(token)).status_code == 403

    assert make_admin(db_session, "  JAWARIA@ucp.edu.pk ") is not None

    # Same token: the role is re-read from the database on each request.
    assert client.get("/api/admin/users", headers=auth(token)).status_code == 200


def test_make_admin_does_not_create_accounts(db_session: Session) -> None:
    from app.seed.make_admin import make_admin

    assert make_admin(db_session, "nobody@ucp.edu.pk") is None
    assert db_session.query(User).count() == 0


def test_make_admin_usage_error() -> None:
    from app.seed.make_admin import main

    assert main([]) == 2
