"""Tests for Task 104 (GET /api/tutorials)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.models.subtype import SUBTYPE_NAMES, SUBTYPE_PARENT
from app.routers.learning import MODULE_IDS as PROGRESS_MODULE_IDS
from app.services.guidance import SUBTYPE_DEFENCE
from app.services.tutorials import MODULE_IDS, SUBTYPE_DEFINITIONS, XP_PER_MODULE

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src" / "config"


def test_lists_nine_modules_in_learning_hub_order(client: TestClient) -> None:
    body = client.get("/api/tutorials").json()

    ids = [t["id"] for t in body["tutorials"]]
    assert ids[0] == "safe-prompting"
    assert ids[1:] == [name.lower().replace(" ", "-") for name in SUBTYPE_NAMES]
    assert body["total"] == 9


def test_needs_no_sign_in(client: TestClient) -> None:
    """SDS 6.2 lists its input as None: reference content, nothing per-user."""
    assert client.get("/api/tutorials").status_code == 200


def test_every_module_has_content(client: TestClient) -> None:
    for tutorial in client.get("/api/tutorials").json()["tutorials"]:
        for field in ("title", "summary", "category", "categoryLabel"):
            assert tutorial[field].strip(), (tutorial["id"], field)
        assert tutorial["practice"]["text"].strip(), tutorial["id"]
        assert tutorial["xp"] == XP_PER_MODULE


def test_attack_modules_sit_under_their_parent_class(client: TestClient) -> None:
    by_title = {t["title"]: t for t in client.get("/api/tutorials").json()["tutorials"]}
    for name in SUBTYPE_NAMES:
        assert by_title[name]["category"] == SUBTYPE_PARENT[name]


def test_practice_is_the_same_defence_aria_gives(client: TestClient) -> None:
    """The Learning Hub and Aria must never disagree about a defence."""
    by_title = {t["title"]: t for t in client.get("/api/tutorials").json()["tutorials"]}
    for name in SUBTYPE_NAMES:
        assert by_title[name]["practice"]["text"] == SUBTYPE_DEFENCE[name]


def test_progress_api_accepts_exactly_these_modules() -> None:
    """One list, so the two endpoints cannot drift apart."""
    assert PROGRESS_MODULE_IDS == MODULE_IDS


def test_progress_reports_xp(client: TestClient) -> None:
    client.post("/api/register", json={"name": "J", "email": "j@ucp.edu.pk", "password": "a-strong-password"})
    token = client.post("/api/login", json={"email": "j@ucp.edu.pk", "password": "a-strong-password"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    for module in ("safe-prompting", "role-override"):
        client.put(f"/api/learning-progress/{module}", json={"status": "completed"}, headers=headers)

    assert client.get("/api/learning-progress", headers=headers).json()["xp"] == 2 * XP_PER_MODULE


def test_definitions_match_the_frontend_word_for_word() -> None:
    """Copied from detection.js; this keeps the copy honest."""
    detection = FRONTEND / "detection.js"
    if not detection.is_file():
        pytest.skip("frontend not present in this checkout")
    source = detection.read_text(encoding="utf-8")
    # Join the JS string literals that follow each sub-type key.
    for name, text in SUBTYPE_DEFINITIONS.items():
        match = re.search(re.escape(f"'{name}':") + r"\s*'([^']*)'", source)
        assert match, f"{name!r} definition not found in detection.js"
        assert match.group(1) == text, name


def test_endpoint_is_documented(client: TestClient) -> None:
    assert "/api/tutorials" in client.get("/openapi.json").json()["paths"]
