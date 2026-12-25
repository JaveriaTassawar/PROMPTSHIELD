"""Admin account management: roles, status, deletion, password reset, audit.

What matters most here is what must NOT happen: a non-admin getting in, the
last admin disappearing, a stale token surviving, or a secret leaking.
"""

from __future__ import annotations

import threading
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.core.security import hash_password
from app.models import (
    AnalysisResult,
    AuditLog,
    LearningProgress,
    PasswordResetToken,
    Prompt,
    SimulationSession,
    User,
)
from app.seed import make_admin as cli
from app.services import admin_users

PASSWORD = "a-strong-password"
HASH = hash_password(PASSWORD)  # once: bcrypt is slow on purpose


def add_user(db: Session, email: str, role: str = "student", **fields) -> User:
    user = User(user_name=email.split("@")[0].title(), email=email, password_hash=HASH, role=role, **fields)
    db.add(user)
    db.commit()
    return user


def sign_in(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    token = client.post("/api/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def boss(db_session: Session) -> User:
    return add_user(db_session, "boss@x.pk", "admin")


@pytest.fixture
def second(db_session: Session) -> User:
    return add_user(db_session, "second@x.pk", "admin")


@pytest.fixture
def student(db_session: Session) -> User:
    return add_user(db_session, "student@x.pk")


@pytest.fixture
def as_admin(client: TestClient, boss: User) -> dict:
    return sign_in(client, boss.email)


def calls(user_id: int) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", "/api/admin/users", None),
        ("GET", "/api/admin/analytics", None),
        ("GET", "/api/admin/overview", None),
        ("GET", "/api/admin/audit-log", None),
        ("GET", f"/api/admin/users/{user_id}", None),
        ("PATCH", f"/api/admin/users/{user_id}/role", {"role": "admin"}),
        ("PATCH", f"/api/admin/users/{user_id}/status", {"is_active": False}),
        ("DELETE", f"/api/admin/users/{user_id}", {"confirm_email": "student@x.pk"}),
        ("POST", f"/api/admin/users/{user_id}/password-reset", None),
    ]


def test_the_list_above_covers_every_admin_endpoint(client: TestClient) -> None:
    """So a new endpoint cannot be added without its access test."""
    paths = client.get("/openapi.json").json()["paths"]
    real = {(m.upper(), p) for p, ops in paths.items() if p.startswith("/api/admin") for m in ops}
    assert real == {(m, p.replace("/users/7", "/users/{user_id}")) for m, p, _ in calls(7)}


# --- access ----------------------------------------------------------------


@pytest.mark.parametrize("role", ["student", "developer", "researcher", "organization"])
def test_non_admins_are_refused_everywhere(client, db_session, student, role) -> None:
    caller = add_user(db_session, f"{role}-caller@x.pk", role)
    headers = sign_in(client, caller.email)

    for method, path, body in calls(student.user_id):
        assert client.request(method, path, json=body, headers=headers).status_code == 403, path

    db_session.refresh(student)
    assert (student.role, student.is_active) == ("student", True)


@pytest.mark.parametrize("header", [None, "Bearer nonsense", "Bearer "])
def test_missing_or_invalid_tokens_are_401(client, student, header) -> None:
    headers = {"Authorization": header} if header else {}
    for method, path, body in calls(student.user_id):
        assert client.request(method, path, json=body, headers=headers).status_code == 401, path


def test_expired_admin_token_is_401(client, boss, student) -> None:
    from app.core.tokens import create_access_token

    stale = create_access_token(boss.user_id, "admin", expires_minutes=-1, session_stamp=boss.session_stamp)
    for method, path, body in calls(student.user_id):
        response = client.request(method, path, json=body, headers={"Authorization": f"Bearer {stale}"})
        assert response.status_code == 401, path


# --- list and detail -------------------------------------------------------


def emails(client, headers, query: str) -> set[str]:
    return {u["email"] for u in client.get(f"/api/admin/users?{query}", headers=headers).json()["users"]}


def test_search_and_status_filters(client, db_session, as_admin, student) -> None:
    add_user(db_session, "gone@x.pk", "developer", is_active=False)

    assert emails(client, as_admin, "search=STUD") == {"student@x.pk"}
    assert emails(client, as_admin, "search=Gone") == {"gone@x.pk"}
    assert emails(client, as_admin, "status=inactive") == {"gone@x.pk"}
    assert emails(client, as_admin, "status=active") == {"boss@x.pk", "student@x.pk"}
    assert emails(client, as_admin, "search=x.pk&role=developer&status=inactive") == {"gone@x.pk"}


@pytest.mark.parametrize("term", ["%25", "_", "%5C", "%27%20OR%201%3D1--"])
def test_search_wildcards_are_literal(client, as_admin, student, term) -> None:
    assert emails(client, as_admin, f"search={term}") == set()


def test_search_total_counts_matches_not_everyone(client, db_session, as_admin) -> None:
    for n in range(3):
        add_user(db_session, f"match{n}@x.pk")
    body = client.get("/api/admin/users?search=match&limit=2", headers=as_admin).json()
    assert (body["total"], len(body["users"]), body["hasMore"]) == (3, 2, True)


def test_detail_has_counts_but_no_prompt_text_or_secret(client, db_session, as_admin, student) -> None:
    prompt = Prompt(user_id=student.user_id, prompt_text="my private words")
    prompt.analysis = AnalysisResult(detection_result=True, prompt_type="Direct Jailbreak", severity_level="High", confidence_score=0.9)
    db_session.add(prompt)
    db_session.commit()

    response = client.get(f"/api/admin/users/{student.user_id}", headers=as_admin)
    body = response.json()

    assert (body["promptsSubmitted"], body["attacksDetected"]) == (1, 1)
    for secret in ("my private words", "password", "session_stamp", student.session_stamp, HASH):
        assert secret not in response.text


def test_unknown_user_is_404(client, as_admin) -> None:
    for method, path, body in calls(9999)[4:]:
        assert client.request(method, path, json=body, headers=as_admin).status_code == 404


# --- role and status -------------------------------------------------------


def test_role_change_applies_at_once_and_is_audited(client, db_session, as_admin, student) -> None:
    headers = sign_in(client, student.email)
    path = f"/api/admin/users/{student.user_id}/role"

    assert client.patch(path, json={"role": "admin"}, headers=as_admin).json()["role"] == "admin"
    assert client.get("/api/admin/users", headers=headers).status_code == 200
    assert client.patch(path, json={"role": "developer"}, headers=as_admin).status_code == 200
    assert client.get("/api/admin/users", headers=headers).status_code == 403

    assert [r.detail for r in db_session.query(AuditLog).order_by(AuditLog.audit_id)] == [
        "student to admin", "admin to developer",
    ]


def test_unknown_role_is_rejected(client, as_admin, student) -> None:
    path = f"/api/admin/users/{student.user_id}/role"
    assert client.patch(path, json={"role": "root"}, headers=as_admin).status_code == 400


def test_no_change_is_not_audited(client, db_session, as_admin, student) -> None:
    base = f"/api/admin/users/{student.user_id}"
    client.patch(f"{base}/role", json={"role": "student"}, headers=as_admin)
    client.patch(f"{base}/status", json={"is_active": True}, headers=as_admin)
    assert db_session.query(AuditLog).count() == 0


def test_deactivation_ends_sessions_for_good(client, as_admin, student) -> None:
    old = sign_in(client, student.email)
    path = f"/api/admin/users/{student.user_id}/status"

    client.patch(path, json={"is_active": False}, headers=as_admin)
    assert client.get("/api/profile", headers=old).status_code == 403
    login = client.post("/api/login", json={"email": student.email, "password": PASSWORD})
    assert login.status_code == 403

    client.patch(path, json={"is_active": True}, headers=as_admin)
    assert client.get("/api/profile", headers=old).status_code == 401  # the old token stays dead
    assert client.get("/api/profile", headers=sign_in(client, student.email)).status_code == 200


# --- the last admin --------------------------------------------------------


def test_last_admin_cannot_be_removed(client, db_session, as_admin, boss) -> None:
    base = f"/api/admin/users/{boss.user_id}"
    assert client.get(base, headers=as_admin).json()["isLastActiveAdmin"] is True

    for response in (
        client.patch(f"{base}/role", json={"role": "student"}, headers=as_admin),
        client.patch(f"{base}/status", json={"is_active": False}, headers=as_admin),
        client.request("DELETE", base, json={"confirm_email": boss.email}, headers=as_admin),
    ):
        assert response.status_code == 409
        assert "last active admin" in response.json()["detail"]

    db_session.refresh(boss)
    assert (boss.role, boss.is_active) == ("admin", True)
    assert db_session.query(AuditLog).count() == 0


def test_a_deactivated_admin_does_not_count_as_a_spare(client, db_session, as_admin, boss) -> None:
    add_user(db_session, "off@x.pk", "admin", is_active=False)
    response = client.patch(f"/api/admin/users/{boss.user_id}/role", json={"role": "student"}, headers=as_admin)
    assert response.status_code == 409
    assert "last active admin" in response.json()["detail"]


def test_own_account_is_off_limits(client, as_admin, boss, second) -> None:
    base = f"/api/admin/users/{boss.user_id}"
    for response in (
        client.patch(f"{base}/role", json={"role": "student"}, headers=as_admin),
        client.post(f"{base}/password-reset", headers=as_admin),
    ):
        assert response.status_code == 409
        assert "your own account" in response.json()["detail"]


def test_an_admin_can_remove_another_admin(client, db_session, as_admin, second) -> None:
    response = client.request(
        "DELETE", f"/api/admin/users/{second.user_id}", json={"confirm_email": second.email}, headers=as_admin
    )
    assert response.status_code == 200
    assert db_session.query(User).filter_by(role="admin").count() == 1


@pytest.mark.parametrize("action", ["demote", "deactivate", "delete"])
def test_two_admins_removing_each_other_at_once(tmp_path, action) -> None:
    """Both requests have already loaded two admins. One must still lose."""
    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        ids = [add_user(db, f"a{n}@x.pk", "admin").user_id for n in range(2)]

    ready = threading.Barrier(2)
    outcomes: list[str] = []

    def attack(actor_id: int, target_id: int) -> None:
        with factory() as db:
            actor, target = db.get(User, actor_id), db.get(User, target_id)
            ready.wait()
            try:
                if action == "demote":
                    admin_users.change_role(db, actor, target, "student")
                elif action == "deactivate":
                    admin_users.set_active(db, actor, target, False)
                else:
                    admin_users.delete_user(db, actor, target)
                db.commit()
                outcomes.append("done")
            except admin_users.ActionRefused:
                outcomes.append("refused")

    threads = [threading.Thread(target=attack, args=pair) for pair in (ids, ids[::-1])]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    with factory() as db:
        assert admin_users.active_admin_count(db) == 1
    assert sorted(outcomes) == ["done", "refused"]
    engine.dispose()


# --- deletion --------------------------------------------------------------


def delete(client, headers, user: User, confirm: str | None = None):
    return client.request(
        "DELETE", f"/api/admin/users/{user.user_id}",
        json={"confirm_email": confirm or user.email}, headers=headers,
    )


def test_deletion_needs_the_matching_email(client, db_session, as_admin, student) -> None:
    assert delete(client, as_admin, student, "other@x.pk").status_code == 400
    assert client.request("DELETE", f"/api/admin/users/{student.user_id}", headers=as_admin).status_code == 400
    assert db_session.get(User, student.user_id) is not None


def test_deletion_removes_personal_records_and_unlinks_prompts(client, db_session, as_admin, student) -> None:
    db_session.add_all([
        Prompt(user_id=student.user_id, prompt_text="kept"),
        SimulationSession(user_id=student.user_id, scenario_name="s", difficulty="Beginner"),
        LearningProgress(user_id=student.user_id, module_name="m"),
    ])
    db_session.commit()
    client.post(f"/api/admin/users/{student.user_id}/password-reset", headers=as_admin)
    # Leaves a logged-out token behind, which must not block the delete.
    client.post("/api/logout", headers=sign_in(client, student.email))

    assert delete(client, as_admin, student).status_code == 200

    db_session.expire_all()
    assert db_session.query(Prompt).one().user_id is None
    assert db_session.query(SimulationSession).count() == 0
    assert db_session.query(LearningProgress).count() == 0
    assert db_session.query(PasswordResetToken).count() == 0
    # The record outlives the account.
    entry = db_session.query(AuditLog).order_by(AuditLog.audit_id.desc()).first()
    assert (entry.action, entry.target_email, entry.actor_email) == ("account_deleted", student.email, "boss@x.pk")


def test_a_deleted_users_token_cannot_open_the_next_account(client, db_session, as_admin) -> None:
    """SQLite hands a deleted user's id to the next sign-up. Without the
    session stamp, the old token would be signed in as the new person."""
    old = add_user(db_session, "old@x.pk")
    old_id, headers = old.user_id, sign_in(client, old.email)
    delete(client, as_admin, old)

    created = client.post("/api/register", json={"name": "New", "email": "new@x.pk", "password": PASSWORD}).json()

    assert created["user_id"] == old_id, "the id was not reused, so this test proves nothing"
    assert client.get("/api/profile", headers=headers).status_code == 401


# --- password reset --------------------------------------------------------


def issue(client, headers, user: User) -> str:
    response = client.post(f"/api/admin/users/{user.user_id}/password-reset", headers=headers)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    return response.json()["token"]


def use(client, token: str, password: str = "a-brand-new-password"):
    return client.post("/api/reset-password", json={"token": token, "password": password})


def test_reset_replaces_the_password_and_ends_sessions(client, as_admin, student) -> None:
    session = sign_in(client, student.email)
    token = issue(client, as_admin, student)
    # Nothing changes until the link is used.
    assert client.get("/api/profile", headers=session).status_code == 200

    assert use(client, token).status_code == 200

    assert client.get("/api/profile", headers=session).status_code == 401
    assert client.post("/api/login", json={"email": student.email, "password": PASSWORD}).status_code == 401
    assert client.get("/api/profile", headers=sign_in(client, student.email, "a-brand-new-password")).status_code == 200


def test_a_link_works_once_and_a_new_one_replaces_it(client, as_admin, student) -> None:
    first, latest = issue(client, as_admin, student), issue(client, as_admin, student)
    assert use(client, first).status_code == 400
    assert use(client, latest).status_code == 200
    assert use(client, latest).status_code == 400


def test_a_weak_password_does_not_use_up_the_link(client, as_admin, student) -> None:
    token = issue(client, as_admin, student)
    assert use(client, token, "short").status_code == 400
    assert use(client, token, "x" * 73).status_code == 400
    assert use(client, token).status_code == 200


def test_expired_link_is_refused(client, db_session, as_admin, student) -> None:
    token = issue(client, as_admin, student)
    db_session.query(PasswordResetToken).one().expires_at = datetime(2020, 1, 1)
    db_session.commit()
    assert use(client, token).status_code == 400


def test_deactivation_cancels_the_link(client, as_admin, student) -> None:
    token = issue(client, as_admin, student)
    path = f"/api/admin/users/{student.user_id}"
    client.patch(f"{path}/status", json={"is_active": False}, headers=as_admin)
    assert client.post(f"{path}/password-reset", headers=as_admin).status_code == 409
    client.patch(f"{path}/status", json={"is_active": True}, headers=as_admin)
    assert use(client, token).status_code == 400


def test_the_token_is_stored_and_logged_nowhere(client, db_session, as_admin, student) -> None:
    token = issue(client, as_admin, student)
    assert db_session.query(PasswordResetToken).one().token_hash != token
    assert token not in client.get("/api/admin/audit-log", headers=as_admin).text


def test_validation_errors_do_not_repeat_the_password(client) -> None:
    for path, body in (
        ("/api/reset-password", {"token": "t", "password": "hunter2"}),
        ("/api/register", {"name": "N", "email": "bad", "password": "hunter2"}),
    ):
        response = client.post(path, json=body)
        assert response.status_code == 400
        assert "hunter2" not in response.text


# --- audit log -------------------------------------------------------------


def test_audit_log_is_newest_first_filtered_and_paged(client, as_admin, student) -> None:
    base = f"/api/admin/users/{student.user_id}"
    client.patch(f"{base}/role", json={"role": "developer"}, headers=as_admin)
    client.patch(f"{base}/status", json={"is_active": False}, headers=as_admin)

    body = client.get("/api/admin/audit-log?limit=1", headers=as_admin).json()
    assert (body["total"], body["hasMore"]) == (2, True)
    assert body["entries"][0]["action"] == "account_deactivated"
    assert body["entries"][0]["created_at"].endswith("Z")  # UTC, said out loud

    filtered = client.get("/api/admin/audit-log?action=role_changed", headers=as_admin).json()
    assert [e["detail"] for e in filtered["entries"]] == ["student to developer"]
    assert client.get("/api/admin/audit-log?action=typo", headers=as_admin).status_code == 400


# --- python -m app.seed.make_admin -----------------------------------------


def test_cli_creates_a_separate_admin_that_can_sign_in(client, db_session) -> None:
    cli.create_admin(db_session, "Faiqa Abid", "Faiqa.Admin@x.pk", PASSWORD)

    headers = sign_in(client, "faiqa.admin@x.pk")
    assert client.get("/api/admin/users", headers=headers).status_code == 200
    entry = db_session.query(AuditLog).one()
    assert (entry.action, entry.actor_email) == ("admin_created", "server command")


@pytest.mark.parametrize(
    "email, password", [("student@x.pk", PASSWORD), ("not-an-email", PASSWORD), ("ok@x.pk", "short")]
)
def test_cli_refuses_bad_input_without_printing_the_password(db_session, student, email, password) -> None:
    with pytest.raises(ValueError) as error:
        cli.create_admin(db_session, "Name", email, password)
    assert password not in str(error.value)
    assert db_session.query(User).filter_by(role="admin").count() == 0


def test_cli_password_reset_ends_sessions(client, db_session, boss, monkeypatch) -> None:
    session = sign_in(client, boss.email)
    monkeypatch.setattr(cli, "getpass", lambda prompt: "a-brand-new-password")

    assert cli._reset_password(db_session, boss.email) == 0

    assert client.get("/api/profile", headers=session).status_code == 401
    assert sign_in(client, boss.email, "a-brand-new-password")


# --- /health ---------------------------------------------------------------


def test_health_reports_api_database_and_model_separately(client, tmp_path, monkeypatch) -> None:
    from app.core.config import get_settings

    # A path that leads nowhere: configured, but not available.
    monkeypatch.setenv("PROMPTSHIELD_MODEL_PATH", str(tmp_path / "missing"))
    get_settings.cache_clear()
    body = client.get("/health").json()
    assert (body["status"], body["database_available"]) == ("ok", True)
    assert (body["model_configured"], body["model_available"]) == (True, False)


def test_health_answers_when_the_database_does_not(tmp_path) -> None:
    from app.core.database import get_db
    from app.main import create_app

    engine = create_engine(f"sqlite:///{tmp_path / 'never_migrated.db'}")
    application = create_app()

    def broken():
        with Session(engine) as db:
            yield db

    application.dependency_overrides[get_db] = broken
    response = TestClient(application).get("/health")

    assert response.status_code == 200
    assert (response.json()["status"], response.json()["database_available"]) == ("ok", False)
    assert "never_migrated" not in response.text
