"""The live overview: real figures from the database, and no prompt text."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.models import AnalysisResult, AttackSubtype, Prompt, SimulationSession, User
from test_admin_management import add_user, as_admin, boss, sign_in, student  # noqa: F401


def analyse(db, user, label="Direct Jailbreak", severity="High", hours_ago=0.0, subtype=None):
    when = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    prompt = Prompt(user_id=user.user_id, prompt_text="my private words", submission_time=when)
    prompt.analysis = AnalysisResult(
        detection_result=label != "Safe", prompt_type=label, severity_level=severity,
        confidence_score=0.9, analysed_at=when,
    )
    if subtype:
        prompt.analysis.subtype = AttackSubtype(subtype_name=subtype)
    db.add(prompt)
    db.commit()


def overview(client, headers, range_name="24h") -> dict:
    response = client.get(f"/api/admin/overview?range={range_name}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_quiet_system_reports_zeros_not_examples(client, as_admin) -> None:
    body = overview(client, as_admin)
    assert set(body["last24h"].values()) == {0}
    assert body["series"] == []
    assert [e["kind"] for e in body["events"]] == ["joined"]  # the admin's own account
    assert (body["users"]["total"], body["users"]["activeNow"]) == (1, 1)


def test_counts_compare_two_24_hour_windows(client, db_session, as_admin, student) -> None:
    analyse(db_session, student, severity="Critical")
    analyse(db_session, student, "Safe", "Low", hours_ago=2)
    analyse(db_session, student, hours_ago=30)
    db_session.add(Prompt(user_id=student.user_id, prompt_text="model offline"))
    db_session.commit()

    assert overview(client, as_admin)["last24h"] == {
        "prompts": 3, "previousPrompts": 1, "attacks": 1, "previousAttacks": 1,
        "critical": 1, "notAnalysed": 1,
    }


def test_the_next_request_sees_new_activity(client, db_session, as_admin, student) -> None:
    before = {e["key"] for e in overview(client, as_admin)["events"]}
    analyse(db_session, student, subtype="Persona Hijacking")
    after = overview(client, as_admin)["events"]

    (new,) = [e for e in after if e["key"] not in before]
    assert after[0]["key"] == new["key"]
    assert (new["kind"], new["actor"], new["classification"], new["subtype"]) == (
        "prompt", "Student", "Direct Jailbreak", "Persona Hijacking",
    )


def test_feed_covers_every_kind_without_prompt_text(client, db_session, as_admin, student) -> None:
    analyse(db_session, student)
    db_session.add(SimulationSession(user_id=student.user_id, scenario_name="Persona", difficulty="Beginner"))
    db_session.commit()
    client.patch(f"/api/admin/users/{student.user_id}/role", json={"role": "developer"}, headers=as_admin)

    response = client.get("/api/admin/overview", headers=as_admin)

    assert {e["kind"] for e in response.json()["events"]} == {"prompt", "joined", "simulation", "audit"}
    assert all(e["at"].endswith("Z") for e in response.json()["events"])
    assert "my private words" not in response.text


def test_a_deleted_users_prompts_stay_in_the_feed_unnamed(client, db_session, as_admin, student) -> None:
    analyse(db_session, student)
    client.request("DELETE", f"/api/admin/users/{student.user_id}", json={"confirm_email": student.email}, headers=as_admin)
    (event,) = [e for e in overview(client, as_admin)["events"] if e["kind"] == "prompt"]
    assert event["actor"] is None


@pytest.mark.parametrize("range_name, expected", [("24h", 2), ("7d", 3), ("30d", 4)])
def test_series_follows_the_range(client, db_session, as_admin, student, range_name, expected) -> None:
    for hours in (1, 5, 24 * 5, 24 * 25):
        analyse(db_session, student, "Safe", "Low", hours_ago=hours)
    series = overview(client, as_admin, range_name)["series"]
    assert sum(row["safe"] for row in series) == expected
    assert [row["hour"] for row in series] == sorted(row["hour"] for row in series)


def test_unknown_range_is_rejected(client, as_admin) -> None:
    assert client.get("/api/admin/overview?range=1y", headers=as_admin).status_code == 400


def test_last_seen_is_recorded_at_most_once_a_minute(client, db_session, as_admin, student) -> None:
    headers = sign_in(client, student.email)
    assert db_session.get(User, student.user_id).last_seen_at is None  # signing in is not yet a request

    def seen():
        db_session.expire_all()
        return db_session.get(User, student.user_id).last_seen_at

    client.get("/api/profile", headers=headers)
    first = seen()
    client.get("/api/profile", headers=headers)
    assert first is not None and seen() == first

    db_session.get(User, student.user_id).last_seen_at = first - timedelta(minutes=10)
    db_session.commit()
    client.get("/api/profile", headers=headers)
    assert seen() >= first


def test_a_busy_database_does_not_fail_the_request(client, db_session, student, monkeypatch) -> None:
    from sqlalchemy.exc import OperationalError

    headers = sign_in(client, student.email)

    def locked():
        raise OperationalError("UPDATE", {}, Exception("database is locked"))

    monkeypatch.setattr(db_session, "commit", locked)
    assert client.get("/api/profile", headers=headers).status_code == 200


def test_user_rows_show_usage_and_sort_by_last_active(client, db_session, as_admin, student) -> None:
    add_user(db_session, "never@x.pk")
    analyse(db_session, student)
    analyse(db_session, student, "Safe", "Low")
    client.get("/api/profile", headers=sign_in(client, student.email))

    users = client.get("/api/admin/users?sort=last_active", headers=as_admin).json()["users"]
    row = next(u for u in users if u["email"] == student.email)

    assert (row["promptsSubmitted"], row["attacksDetected"]) == (2, 1)
    assert users[-1]["email"] == "never@x.pk" and users[-1]["lastSeenAt"] is None


def test_detail_lists_recent_analyses(client, db_session, as_admin, student) -> None:
    for _ in range(6):
        analyse(db_session, student)
    response = client.get(f"/api/admin/users/{student.user_id}", headers=as_admin)
    assert len(response.json()["recentAnalyses"]) == 5
    assert "my private words" not in response.text
