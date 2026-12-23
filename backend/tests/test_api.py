"""Behavior, accounting, concurrency, and local authorization checks."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("JWT_SECRET", "unit-test-jwt-secret-longer-than-32-characters")
os.environ.setdefault("SERVICE_API_KEY", "unit-test-service-key-longer-than-32-characters")

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.db import transaction
from app.ledger import LedgerError, reserve
from app.main import create_app


SOURCE_DIR = Path(__file__).resolve().parents[3] / "waf_rl_demo" / "results"


@pytest.fixture
def setup(tmp_path):
    research_dir = SOURCE_DIR
    if not research_dir.is_dir():
        # Portable unit fixture for the backend-only handover. In this
        # workspace the tests instead read the actual original research files.
        research_dir = tmp_path / "research"
        research_dir.mkdir()
        for filename, mode, first, baseline, requests in (
            ("current_demo.json", "hierarchical", 42, 7, 100),
            ("current_subpolicies.json", "subpolicies", 30, 8, 80),
        ):
            first_name = "master" if mode == "hierarchical" else "trained"
            source = {
                "schema_version": 1,
                "finished_at_utc": "2026-11-22T19:20:00+00:00",
                "mode": mode,
                "security": "high",
                "policies": {
                    first_name: {"overall": {"requests": requests, "success_evidence": first, "blocked": 0, "errors": 0}},
                    "random": {"overall": {"requests": requests, "success_evidence": baseline, "blocked": 0, "errors": 0}},
                },
            }
            (research_dir / filename).write_text(json.dumps(source), encoding="utf-8")
    settings = Settings(
        database_path=tmp_path / "tokens.db",
        jwt_secret="unit-test-jwt-secret-longer-than-32-characters",
        service_api_key="unit-test-service-key-longer-than-32-characters",
        demo_mode=True,
        research_results_dir=research_dir,
        cors_origins=("http://localhost:5173",),
    )
    with TestClient(create_app(settings)) as client:
        yield client, settings


def user(client, email="member@example.edu"):
    response = client.post("/auth/register", json={"email": email, "password": "correct-horse-battery"})
    assert response.status_code == 201, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def service(settings):
    return {"X-Service-Key": settings.service_api_key}


def test_pricing_validation_and_empty_selection(setup):
    client, _ = setup
    assert client.get("/tokens/pricing").json()["base_cost"] == 2
    assert client.post("/tokens/estimate", json={"categories": []}).json()["cost"] == 0
    assert client.post("/tokens/estimate", json={"categories": ["sqli"]}).json()["cost"] == 6
    assert client.post("/tokens/estimate", json={"categories": ["xss", "sqli"]}).json()["cost"] == 10
    assert client.post("/tokens/estimate", json={"categories": ["sqli", "sqli"]}).status_code == 422
    assert client.post("/tokens/estimate", json={"categories": ["other"]}).status_code == 422
    assert client.post("/tokens/estimate", json={"categories": ["sqli"], "cost": 0}).status_code == 422


def test_registration_wallet_commit_and_idempotency(setup):
    client, settings = setup
    auth = user(client)
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 100
    reserve_body = {"categories": ["sqli", "xss"], "idempotency_key": "request-0001"}
    first = client.post("/tokens/reserve", headers=auth, json=reserve_body)
    assert first.status_code == 200, first.text
    assert first.json()["cost"] == 10
    second = client.post("/tokens/reserve", headers=auth, json=reserve_body)
    assert second.json() == first.json()
    wallet = client.get("/tokens/me", headers=auth).json()
    assert (wallet["balance"], wallet["reserved"], wallet["available"]) == (100, 10, 90)
    reservation_id = first.json()["reservation_id"]
    commit = {"reservation_id": reservation_id, "idempotency_key": "settle-0001", "report_id": "assessment-123"}
    assert client.post("/tokens/commit", headers=auth, json=commit).status_code == 403
    committed = client.post("/tokens/commit", headers=service(settings), json=commit)
    assert committed.status_code == 200, committed.text
    assert committed.json()["status"] == "committed"
    assert client.post("/tokens/commit", headers=service(settings), json=commit).json() == committed.json()
    changed_report = {**commit, "idempotency_key": "settle-0002", "report_id": "different-report"}
    assert client.post("/tokens/commit", headers=service(settings), json=changed_report).status_code == 409
    replayed_reserve = client.post("/tokens/reserve", headers=auth, json=reserve_body).json()
    assert replayed_reserve["reservation_id"] == reservation_id
    assert replayed_reserve["status"] == "committed"
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 90
    events = client.get("/tokens/history", headers=auth).json()["items"]
    assert [event["type"] for event in events].count("commit") == 1
    assert [event["type"] for event in events].count("reserve") == 1
    assert any(event["report_id"] == "assessment-123" for event in events)
    first_page = client.get("/tokens/history?limit=1&offset=0", headers=auth).json()
    assert len(first_page["items"]) == 1
    assert first_page["total"] == 3
    assert first_page["next_offset"] == 1


def test_release_and_conflicting_requests(setup):
    client, settings = setup
    auth = user(client)
    first = client.post("/tokens/reserve", headers=auth, json={"categories": ["sqli"], "idempotency_key": "request-0002"}).json()
    conflict = client.post("/tokens/reserve", headers=auth, json={"categories": ["xss"], "idempotency_key": "request-0002"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    released = client.post("/tokens/release", headers=service(settings), json={"reservation_id": first["reservation_id"], "idempotency_key": "release-0002"})
    assert released.status_code == 200
    assert released.json()["status"] == "released"
    assert client.get("/tokens/me", headers=auth).json()["available"] == 100
    late = client.post("/tokens/commit", headers=service(settings), json={"reservation_id": first["reservation_id"], "idempotency_key": "late-0002"})
    assert late.status_code == 409
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 100


def test_demo_failure_insufficient_and_cross_user_authorization(setup):
    client, _ = setup
    owner = user(client)
    other = user(client, "other@example.edu")
    reservation = client.post("/tokens/reserve", headers=owner, json={"categories": ["xss"], "idempotency_key": "request-0003"}).json()
    body = {"reservation_id": reservation["reservation_id"], "outcome": "failure", "idempotency_key": "failure-0003"}
    assert client.post("/demo/settle", headers=other, json=body).status_code == 404
    released = client.post("/demo/settle", headers=owner, json=body)
    assert released.status_code == 200
    assert released.json()["status"] == "released"
    assert client.get("/tokens/me", headers=owner).json()["available"] == 100
    insufficient = client.post("/demo/insufficient", headers=owner, json={"idempotency_key": "insufficient-0003"})
    assert insufficient.status_code == 409
    assert insufficient.json()["error"]["code"] == "INSUFFICIENT_BALANCE"
    assert client.get("/tokens/me", headers=owner).json()["balance"] == 100


def test_real_insufficient_balance_and_zero_cost(setup):
    client, settings = setup
    auth = user(client)
    zero = client.post("/tokens/reserve", headers=auth, json={"categories": [], "idempotency_key": "zero-000001"})
    assert zero.status_code == 200
    assert zero.json()["cost"] == 0
    assert client.post("/tokens/commit", headers=service(settings), json={"reservation_id": zero.json()["reservation_id"], "idempotency_key": "zero-commit-1"}).status_code == 200
    for index in range(10):
        held = client.post("/tokens/reserve", headers=auth, json={"categories": ["sqli", "xss"], "idempotency_key": f"fill-{index:04d}"})
        assert held.status_code == 200, held.text
        done = client.post("/tokens/commit", headers=service(settings), json={"reservation_id": held.json()["reservation_id"], "idempotency_key": f"done-{index:04d}"})
        assert done.status_code == 200, done.text
    assert client.get("/tokens/me", headers=auth).json()["available"] == 0
    rejected = client.post("/tokens/reserve", headers=auth, json={"categories": ["sqli"], "idempotency_key": "overdraw-1"})
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "INSUFFICIENT_BALANCE"


def test_expiry_releases_hold_and_blocks_late_commit(setup):
    client, settings = setup
    auth = user(client)
    held = client.post("/tokens/reserve", headers=auth, json={"categories": ["sqli"], "idempotency_key": "expiry-0001"}).json()
    with transaction(settings.database_path) as connection:
        connection.execute("UPDATE reservations SET expires_at = ? WHERE id = ?", ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), held["reservation_id"]))
    late = client.post("/tokens/commit", headers=service(settings), json={"reservation_id": held["reservation_id"], "idempotency_key": "expiry-done"})
    assert late.status_code == 409
    # The late failed settlement itself must persist the hold release.
    with transaction(settings.database_path) as connection:
        wallet = connection.execute("SELECT reserved FROM wallets WHERE user_id = (SELECT user_id FROM reservations WHERE id = ?)", (held["reservation_id"],)).fetchone()
        assert wallet["reserved"] == 0
    assert client.get("/tokens/me", headers=auth).json()["available"] == 100
    replay = client.post("/tokens/reserve", headers=auth, json={"categories": ["sqli"], "idempotency_key": "expiry-0001"})
    assert replay.json()["status"] == "expired"
    assert any(item["type"] == "expire" for item in client.get("/tokens/history", headers=auth).json()["items"])


def test_concurrent_reservations_never_overspend(setup):
    client, settings = setup
    auth = user(client)
    user_id = client.get("/tokens/me", headers=auth).json()["user_id"]

    def one(index):
        try:
            return reserve(settings.database_path, user_id, ["sqli", "xss"], f"parallel-{index:04d}")["cost"]
        except LedgerError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(one, range(20)))
    assert results.count(10) == 10
    assert results.count("INSUFFICIENT_BALANCE") == 10
    assert client.get("/tokens/me", headers=auth).json()["reserved"] == 100


def test_reports_are_read_only_whitelisted_and_authenticated(setup):
    client, _ = setup
    assert client.get("/reports").status_code == 401
    auth = user(client)
    response = client.get("/reports", headers=auth)
    assert response.status_code == 200
    items = response.json()["items"]
    assert {item["id"] for item in items} == {"current_demo", "current_subpolicies"}
    current = client.get("/reports/current_demo", headers=auth).json()
    assert current["label"] == "Historical research result"
    assert [(metric["success_evidence"], metric["requests"]) for metric in current["metrics"]] == [(42, 100), (7, 100)]
    assert "payload_choices" not in response.text
    assert client.get("/reports/../secret", headers=auth).status_code in {404, 400}


def test_demo_can_be_disabled(setup):
    client, settings = setup
    auth = user(client)
    held = client.post("/tokens/reserve", headers=auth, json={"categories": ["sqli"], "idempotency_key": "disabled-001"}).json()
    with TestClient(create_app(replace(settings, demo_mode=False))) as secure_client:
        assert secure_client.get("/tokens/me", headers=auth).json()["reserved"] == 6
        response = secure_client.post("/demo/settle", headers=auth, json={"reservation_id": held["reservation_id"], "outcome": "success", "idempotency_key": "disabled-002"})
        assert response.status_code == 404

