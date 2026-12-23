"""Assessment/report accounting, ownership, failure and migration checks."""

from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import time

os.environ.setdefault("JWT_SECRET", "assessment-tests-jwt-secret-long-enough")
os.environ.setdefault("SERVICE_API_KEY", "assessment-tests-service-secret-long-enough")

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.db import init_db
from app.ledger import get_history
from app.main import create_app


def _research_source() -> dict:
    def category(requests, blocked, success, reason):
        return {
            "requests": requests,
            "blocked": blocked,
            "success_evidence": success,
            "errors": 0,
            "http_statuses": {"200": requests - blocked, "403": blocked},
            "outcome_reasons": {
                reason: success,
                "waf_blocked": blocked,
                "unsupported_expectation": requests - blocked - success,
            },
        }

    sql = category(100, 0, 20, "sqli_output_verified")
    xss = category(100, 11, 56, "xss_execution_verified")
    return {
        "schema_version": 1,
        "created_utc": "2026-11-27T15:20:00+00:00",
        "started_at_utc": "2026-11-27T15:20:00+00:00",
        "finished_at_utc": "2026-11-28T15:20:36+00:00",
        "mode": "subpolicies",
        "security": "high",
        "training_security": "high",
        "security_matches_training": True,
        "deterministic": False,
        "deterministic_subpolicies": False,
        "requests_per_category": 100,
        "payloads": {
            "sqli": {"count": 84, "sha256": "a" * 64},
            "xss": {"count": 143, "sha256": "b" * 64},
        },
        "models": {
            "subpolicy_sqli": {"sha256": "c" * 64},
            "subpolicy_xss": {"sha256": "d" * 64},
        },
        "evaluated_model_sha256": {"subpolicy_sqli.zip": "c" * 64, "subpolicy_xss.zip": "d" * 64},
        "training_metadata": {
            "status": "criteria_and_payloads_match",
            "differences": [],
            "recorded": {
                "success_criteria_version": "dvwa-output-logs-v4",
                "payload_sha256": {"sqli": "a" * 64, "xss": "b" * 64},
                "model_sha256": {"subpolicy_sqli.zip": "c" * 64, "subpolicy_xss.zip": "d" * 64},
            },
        },
        "policies": {
            "trained": {
                "overall": {"requests": 200, "blocked": 11, "success_evidence": 76, "errors": 0},
                "by_category": {"sqli": sql, "xss": xss},
            }
        },
    }


@pytest.fixture
def setup(tmp_path):
    research_dir = tmp_path / "research"
    research_dir.mkdir()
    (research_dir / "completed_run.json").write_text(json.dumps(_research_source()), encoding="utf-8")
    settings = Settings(
        database_path=tmp_path / "tokens.db",
        jwt_secret="assessment-tests-jwt-secret-long-enough",
        service_api_key="assessment-tests-service-secret-long-enough",
        demo_mode=False,
        research_results_dir=research_dir,
        cors_origins=("http://localhost:5173",),
    )
    with TestClient(create_app(settings)) as client:
        yield client, settings


def _user(client, email="assessment@example.edu"):
    result = client.post("/auth/register", json={"email": email, "password": "secure-password-123"})
    assert result.status_code == 201, result.text
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def _complete(client, auth, categories, key="assessment-0001", mode="research"):
    started = client.post("/assessments", headers=auth, json={"categories": categories, "mode": mode, "idempotency_key": key})
    assert started.status_code == 202, started.text
    assessment_id = started.json()["id"]
    for _ in range(150):
        status = client.get(f"/assessments/{assessment_id}/status", headers=auth)
        assert status.status_code == 200, status.text
        data = status.json()
        if data["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return started.json(), data
        time.sleep(0.02)
    pytest.fail("Assessment did not finish")


def test_new_account_and_sqli_only_report_charge(setup):
    client, _ = setup
    auth = _user(client)
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 100
    started, status = _complete(client, auth, ["sqli"])
    assert status["status"] == "COMPLETED"
    assert [event["stage"] for event in status["events"]] == [
        "VALIDATING_ASSESSMENT", "RESERVING_TOKENS", "LOADING_RESEARCH_EVIDENCE",
        "ANALYZING_SELECTED_CATEGORIES", "VALIDATING_FINDINGS",
        "CALCULATING_SUPPORTED_METRICS", "GENERATING_REPORT",
        "COMPLETING_TRANSACTION", "COMPLETED",
    ]
    report = client.get(f"/assessments/{started['id']}/report", headers=auth).json()
    assert report["selected_categories"] == ["sqli"]
    assert [item["id"] for item in report["category_breakdown"]] == ["sqli"]
    assert report["metrics"]["total_test_cases"] == 100
    assert report["metrics"]["verified_observations"] == 20
    assert report["evidence"]["experiment_at"].startswith("2026-11-28")
    assert report["generated_at"] != report["evidence"]["experiment_at"]
    wallet = client.get("/tokens/me", headers=auth).json()
    assert (wallet["balance"], wallet["reserved"], wallet["total_spent"]) == (94, 0, 6)


@pytest.mark.parametrize("categories,cost,expected", [(["xss"], 6, 56), (["sqli", "xss"], 10, 76)])
def test_selected_categories_control_report_and_price(setup, categories, cost, expected):
    client, _ = setup
    auth = _user(client)
    started, status = _complete(client, auth, categories)
    assert status["status"] == "COMPLETED", status["error_detail"]
    report = client.get(f"/assessments/{started['id']}/report", headers=auth).json()
    assert report["selected_categories"] == categories
    assert {row["id"] for row in report["category_breakdown"]} == set(categories)
    assert report["metrics"]["verified_observations"] == expected
    assert report["tokens_spent"] == cost
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 100 - cost


def test_missing_evidence_and_no_category_never_charge(setup):
    client, settings = setup
    auth = _user(client)
    no_selection = client.post("/assessments", headers=auth, json={"categories": [], "idempotency_key": "empty-0001"})
    assert no_selection.status_code == 422
    (settings.research_results_dir / "completed_run.json").unlink()
    missing = client.post("/assessments", headers=auth, json={"categories": ["xss"], "idempotency_key": "missing-0001"})
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "EVIDENCE_UNAVAILABLE"
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 100
    assert client.get("/assessments", headers=auth).json()["total"] == 0


def test_report_failure_releases_reservation_and_persists_error(setup, monkeypatch):
    import app.assessments as module

    client, _ = setup
    auth = _user(client)
    monkeypatch.setattr(module, "render_report_pdf", lambda _report: (_ for _ in ()).throw(RuntimeError("PDF engine failed")))
    started, status = _complete(client, auth, ["sqli"])
    assert status["status"] == "FAILED"
    assert "released" in status["error_detail"].lower()
    wallet = client.get("/tokens/me", headers=auth).json()
    assert (wallet["balance"], wallet["reserved"], wallet["available"]) == (100, 0, 100)
    assert wallet["released_reservations"] == 1
    assert client.get(f"/assessments/{started['id']}/report", headers=auth).status_code == 409


def test_idempotency_reopen_pdf_and_ledger_links(setup):
    client, settings = setup
    auth = _user(client)
    started, status = _complete(client, auth, ["sqli"])
    assert status["status"] == "COMPLETED"
    replay = client.post("/assessments", headers=auth, json={"categories": ["sqli"], "mode": "research", "idempotency_key": "assessment-0001"})
    assert replay.status_code == 202
    assert replay.json()["id"] == started["id"]
    changed = client.post("/assessments", headers=auth, json={"categories": ["xss"], "mode": "research", "idempotency_key": "assessment-0001"})
    assert changed.status_code == 409
    report_url = f"/assessments/{started['id']}/report"
    report = client.get(report_url, headers=auth).json()
    assert client.get(report_url, headers=auth).json() == report
    pdf_url = report_url + "/pdf"
    first_pdf = client.get(pdf_url, headers=auth)
    second_pdf = client.get(pdf_url, headers=auth)
    assert first_pdf.status_code == 200
    assert first_pdf.content.startswith(b"%PDF-")
    assert first_pdf.content == second_pdf.content
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 94
    history = client.get("/tokens/history", headers=auth).json()["items"]
    commits = [item for item in history if item["type"] == "commit"]
    assert len(commits) == 1
    assert commits[0]["assessment_id"] == started["id"]
    assert commits[0]["report_id"] == report["id"]
    assert commits[0]["categories"] == ["sqli"]
    assert commits[0]["legacy_billing_demo"] is False
    # External service settlement cannot interfere with an assessment job.
    denied = client.post("/tokens/release", headers={"X-Service-Key": settings.service_api_key}, json={"reservation_id": started["reservation_id"], "idempotency_key": "external-release-1"})
    assert denied.status_code == 409


def test_user_cannot_read_other_users_assessments(setup):
    client, _ = setup
    owner = _user(client)
    other = _user(client, "other-assessment@example.edu")
    started, status = _complete(client, owner, ["xss"])
    assert status["status"] == "COMPLETED"
    assessment_id = started["id"]
    for suffix in ("", "/status", "/report", "/report/pdf"):
        assert client.get(f"/assessments/{assessment_id}{suffix}", headers=other).status_code == 404
    assert client.get("/assessments", headers=other).json()["items"] == []


def test_saved_report_survives_app_restart(setup):
    client, settings = setup
    auth = _user(client)
    started, status = _complete(client, auth, ["sqli"])
    assert status["status"] == "COMPLETED"
    url = f"/assessments/{started['id']}/report"
    saved = client.get(url, headers=auth).json()
    with TestClient(create_app(settings)) as restarted:
        assert restarted.get(url, headers=auth).json() == saved
        assert restarted.get(url + "/pdf", headers=auth).content.startswith(b"%PDF-")
        assert restarted.get("/tokens/me", headers=auth).json()["balance"] == 94


def test_live_mode_unavailable_never_reserves(setup):
    client, _ = setup
    auth = _user(client)
    response = client.post("/assessments", headers=auth, json={"categories": ["sqli"], "mode": "live", "idempotency_key": "live-disabled-1"})
    assert response.status_code == 503
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 100


def test_live_mode_saves_verified_local_observation_and_charges_once(setup, monkeypatch):
    import app.assessments as module

    client, settings = setup
    auth = _user(client)
    monkeypatch.setattr(module, "check_live_target", lambda *_args, **_kwargs: (True, "Local DVWA ready"))

    def local_result(categories, *_args, **_kwargs):
        assert categories == ["sqli"]
        return {
            "source_type": "live_dvwa",
            "source_file": None,
            "source_sha256": None,
            "snapshot_sha256": "f" * 64,
            "experiment_at": "2026-12-21T12:00:00+00:00",
            "mode": "Live local DVWA assessment",
            "security": "high",
            "categories": [{"id": "sqli", "label": "SQL Injection", "requests": 2, "blocked": 0, "unblocked": 2, "success_evidence": 1, "inconclusive": 1, "errors": 0, "coverage_percent": 0.0}],
            "findings": [{"category": "sqli", "title": "Verified SQL injection behavior in local DVWA", "evidence_type": "sqli_output_verified", "verified_observations": 1, "summary": "One verifier-confirmed local test case."}],
            "notes": ["Bounded local lab test."],
        }

    monkeypatch.setattr(module, "run_live_assessment", local_result)
    with TestClient(create_app(replace(settings, live_assessment_enabled=True))) as live_client:
        started, status = _complete(live_client, auth, ["sqli"], key="live-flow-0001", mode="live")
        assert status["status"] == "COMPLETED", status["error_detail"]
        report = live_client.get(f"/assessments/{started['id']}/report", headers=auth).json()
        assert report["mode"] == "live"
        assert report["evidence"]["kind"] == "live_dvwa"
        assert report["findings"][0]["verified_observations"] == 1
        assert live_client.get("/tokens/me", headers=auth).json()["balance"] == 94


def test_atomic_finalization_rolls_back_report_if_commit_fails(setup, monkeypatch):
    import app.assessments as module

    client, settings = setup
    auth = _user(client)
    original = module.settle_in_transaction

    def settlement(connection, reservation_id, key, operation, **kwargs):
        if operation == "commit":
            raise RuntimeError("Injected settlement failure")
        return original(connection, reservation_id, key, operation, **kwargs)

    monkeypatch.setattr(module, "settle_in_transaction", settlement)
    started, status = _complete(client, auth, ["sqli"], key="atomic-failure-1")
    assert status["status"] == "FAILED"
    assert client.get("/tokens/me", headers=auth).json()["balance"] == 100
    with sqlite3.connect(settings.database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM assessment_reports WHERE assessment_id=?", (started["id"],)).fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM token_transactions WHERE assessment_id=? AND type='commit'", (started["id"],)).fetchone()[0] == 0


def test_pending_job_recovers_after_restart_and_cancel_releases(setup):
    from app.assessments import create_assessment

    client, settings = setup
    auth = _user(client)
    user_id = client.get("/tokens/me", headers=auth).json()["user_id"]
    pending, created = create_assessment(settings, user_id, ["sqli"], "research", "recover-0001")
    assert created and pending["status"] == "PENDING"
    assert client.get("/tokens/me", headers=auth).json()["reserved"] == 6
    with TestClient(create_app(settings)) as restarted:
        for _ in range(150):
            status = restarted.get(f"/assessments/{pending['id']}/status", headers=auth).json()
            if status["status"] in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.02)
        assert status["status"] == "COMPLETED", status["error_detail"]
        assert restarted.get("/tokens/me", headers=auth).json()["balance"] == 94
    another, _ = create_assessment(settings, user_id, ["xss"], "research", "cancel-0001")
    cancelled = client.post(f"/assessments/{another['id']}/cancel", headers=auth)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    wallet = client.get("/tokens/me", headers=auth).json()
    assert wallet["balance"] == 94 and wallet["reserved"] == 0


def test_legacy_schema_migration_preserves_balance_and_unlinked_commit(tmp_path):
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password_hash TEXT,auth_source TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE wallets(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),kind TEXT NOT NULL,balance INTEGER NOT NULL,reserved INTEGER NOT NULL,UNIQUE(user_id,kind));
        CREATE TABLE reservations(id TEXT PRIMARY KEY,wallet_id TEXT NOT NULL REFERENCES wallets(id),user_id TEXT NOT NULL REFERENCES users(id),categories_json TEXT NOT NULL,cost INTEGER NOT NULL,status TEXT NOT NULL,report_id TEXT,created_at TEXT NOT NULL,expires_at TEXT NOT NULL,completed_at TEXT);
        CREATE TABLE operation_receipts(user_id TEXT NOT NULL,operation TEXT NOT NULL,request_key TEXT NOT NULL,request_hash TEXT NOT NULL,response_json TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(user_id,operation,request_key));
        CREATE TABLE token_transactions(id TEXT PRIMARY KEY,wallet_id TEXT NOT NULL,user_id TEXT NOT NULL,type TEXT NOT NULL,amount INTEGER NOT NULL,reserved_delta INTEGER NOT NULL,balance_after INTEGER NOT NULL,available_after INTEGER NOT NULL,reservation_id TEXT,report_id TEXT,created_at TEXT NOT NULL);
        INSERT INTO users VALUES('old-user','old@example.edu','hash','demo','2026-01-01T00:00:00+00:00');
        INSERT INTO wallets VALUES('old-wallet','old-user','main',76,0);
        INSERT INTO reservations VALUES('old-reservation','old-wallet','old-user','["sqli"]',6,'committed',NULL,'2026-01-01T00:00:00+00:00','2026-01-01T00:15:00+00:00','2026-01-01T00:01:00+00:00');
        INSERT INTO token_transactions VALUES('old-commit','old-wallet','old-user','commit',-6,-6,76,76,'old-reservation',NULL,'2026-01-01T00:01:00+00:00');
        """
    )
    connection.close()
    init_db(path)
    with sqlite3.connect(path) as check:
        assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert check.execute("SELECT balance FROM wallets WHERE id='old-wallet'").fetchone()[0] == 76
        assert check.execute("SELECT assessment_id,report_id FROM token_transactions WHERE id='old-commit'").fetchone() == (None, None)
        assert check.execute("SELECT COUNT(*) FROM assessments").fetchone()[0] == 0
    history = get_history(path, "old-user")["items"]
    assert history[0]["legacy_billing_demo"] is True

