"""Tests for Task 66: status codes match SDS §6.4.

One test per code in the SDS table, each through a real endpoint, plus
two guards:

  - the OpenAPI schema advertises no code outside the agreed set, so a
    new one cannot slip in unnoticed
  - a crash still returns JSON *with CORS headers*, so the browser lets
    the frontend read it instead of reporting "could not reach server"
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import (
    ALLOWED_STATUS_CODES,
    INTERNAL_ERROR_DETAIL,
    SDS_STATUS_CODES,
)
from app.main import create_app
from app.models.user import User

ACCOUNT = {
    "name": "Jawaria",
    "email": "jawaria@ucp.edu.pk",
    "password": "a-strong-password",
}
FRONTEND_ORIGIN = "http://localhost:5173"


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def token(client: TestClient) -> str:
    client.post("/api/register", json=ACCOUNT)
    return client.post(
        "/api/login",
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]},
    ).json()["access_token"]


# --- one test per row of the SDS §6.4 table ---------------------------------


def test_200_request_successful(client: TestClient, token: str) -> None:
    assert client.get("/api/profile", headers=auth(token)).status_code == 200


def test_201_resource_created(client: TestClient) -> None:
    assert client.post("/api/register", json=ACCOUNT).status_code == 201


def test_400_invalid_request(client: TestClient) -> None:
    """FastAPI's default here is 422; the SDS says 400."""
    response = client.post("/api/register", json=dict(ACCOUNT, email="not-an-email"))

    assert response.status_code == 400


def test_400_keeps_the_field_level_body(client: TestClient) -> None:
    """Only the status changed. The frontend's errorMessage() reads
    detail[0].msg, so the body must stay FastAPI's list of errors."""
    detail = client.post(
        "/api/register", json=dict(ACCOUNT, password="x")
    ).json()["detail"]

    assert isinstance(detail, list)
    assert {"loc", "msg", "type"} <= set(detail[0])


def test_400_for_bad_query_parameters(client: TestClient, token: str) -> None:
    assert client.get(
        "/api/history?limit=0", headers=auth(token)
    ).status_code == 400


def test_401_unauthorized_access(client: TestClient) -> None:
    assert client.get("/api/profile").status_code == 401


def test_403_forbidden(client: TestClient, token: str) -> None:
    assert client.get("/api/admin/users", headers=auth(token)).status_code == 403


def test_404_resource_not_found(client: TestClient, token: str) -> None:
    assert client.get(
        "/api/scenarios/no-such-scenario", headers=auth(token)
    ).status_code == 404


def test_404_for_an_unknown_route(client: TestClient) -> None:
    assert client.get("/api/does-not-exist").status_code == 404


def test_500_internal_server_error_is_json_with_cors(
    db_session: Session,
) -> None:
    """A crash must come back as JSON the frontend can read.

    Without the catch-all, Starlette answers outside CORSMiddleware: no
    Access-Control-Allow-Origin header, so the browser hides the
    response and the frontend reports the server as unreachable.
    """
    application = create_app()

    @application.get("/api/_boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(application, raise_server_exceptions=False) as client:
        response = client.get("/api/_boom", headers={"Origin": FRONTEND_ORIGIN})

    assert response.status_code == 500
    assert response.json() == {"detail": INTERNAL_ERROR_DETAIL}
    assert response.headers.get("access-control-allow-origin") == FRONTEND_ORIGIN
    assert "secret internal detail" not in response.text


# --- the documented additions ------------------------------------------------


def test_409_duplicate_email_is_kept(client: TestClient) -> None:
    """Outside the SDS table on purpose -- see app/core/errors.py."""
    client.post("/api/register", json=ACCOUNT)

    assert client.post("/api/register", json=ACCOUNT).status_code == 409


def test_deactivated_account_is_403_not_401(
    client: TestClient, token: str, db_session: Session
) -> None:
    db_session.query(User).filter_by(email=ACCOUNT["email"]).one().is_active = False
    db_session.commit()

    assert client.get("/api/profile", headers=auth(token)).status_code == 403


# --- guards --------------------------------------------------------------------


def test_no_endpoint_returns_422(client: TestClient) -> None:
    """Every validation failure goes through the 400 handler."""
    responses = [
        client.post("/api/register", json={}),
        client.post("/api/login", json={}),
        client.post("/api/register", json=dict(ACCOUNT, role="admin")),
    ]

    assert [r.status_code for r in responses] == [400, 400, 400]


def test_openapi_advertises_only_agreed_codes(client: TestClient) -> None:
    """/docs is what Rana reads. A code here outside the agreed set is
    either a mistake or a decision that belongs in app/core/errors.py."""
    paths = client.get("/openapi.json").json()["paths"]

    advertised = {
        int(code)
        for operations in paths.values()
        for operation in operations.values()
        for code in operation.get("responses", {})
    }

    assert 422 not in advertised
    assert advertised <= ALLOWED_STATUS_CODES, advertised - ALLOWED_STATUS_CODES


def test_sds_table_is_reproduced_exactly() -> None:
    """The constant must match SDS §6.4 row for row."""
    assert SDS_STATUS_CODES == {200, 201, 400, 401, 403, 404, 500}
