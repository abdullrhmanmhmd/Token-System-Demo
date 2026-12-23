"""Optional full API check against the isolated loopback DVWA Docker lab.

Run manually with ``python tests/run_live_lab_check.py`` after starting and
initializing docker-compose.live.yml. Uses a disposable SQLite database and
the normal backend workflow, including real verifier-confirmed live probes.
"""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from fastapi.testclient import TestClient


os.environ.setdefault("JWT_SECRET", "live-lab-check-jwt-secret-0123456789")
os.environ.setdefault("SERVICE_API_KEY", "live-lab-check-service-secret-0123456789")
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> None:
    original = BACKEND.parents[1] / "waf_rl_demo"
    with TemporaryDirectory(prefix="sentinel-live-api-") as directory:
        settings = Settings(
            database_path=Path(directory) / "live-check.db",
            jwt_secret="live-lab-check-jwt-secret-0123456789",
            service_api_key="live-lab-check-service-secret-0123456789",
            demo_mode=False,
            research_results_dir=original / "results",
            cors_origins=("http://localhost:5173",),
            live_assessment_enabled=True,
            live_dvwa_base_url="http://127.0.0.1:8081",
            live_log_dir=BACKEND / "data" / "live-logs",
            live_lab_root=original,
        )
        with TestClient(create_app(settings)) as client:
            registered = client.post(
                "/auth/register",
                json={"email": f"live-check-{uuid4().hex}@example.edu", "password": "correct-horse-battery"},
            )
            assert registered.status_code == 201, registered.text
            headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
            availability = client.get("/assessments/evidence", headers=headers)
            assert availability.status_code == 200, availability.text
            assert availability.json()["live"]["available"], availability.json()["live"]["reason"]

            request = {"categories": ["sqli", "xss"], "mode": "live", "idempotency_key": str(uuid4())}
            started = client.post("/assessments", headers=headers, json=request)
            assert started.status_code == 202, started.text
            assessment_id = started.json()["id"]
            replay = client.post("/assessments", headers=headers, json=request)
            assert replay.status_code == 202 and replay.json()["id"] == assessment_id, replay.text

            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                state = client.get(f"/assessments/{assessment_id}/status", headers=headers).json()
                if state["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
                    break
                time.sleep(0.2)
            else:
                raise AssertionError("Live assessment did not complete within 90 seconds")
            assert state["status"] == "COMPLETED", state

            response = client.get(f"/assessments/{assessment_id}/report", headers=headers)
            assert response.status_code == 200, response.text
            report = response.json()
            assert report["evidence"]["security_level"] == "low"
            assert {item["id"] for item in report["category_breakdown"]} == {"sqli", "xss"}
            assert {item["category"] for item in report["findings"]} == {"sqli", "xss"}
            assert report["metrics"]["verified_observations"] == 2

            pdf = client.get(f"/assessments/{assessment_id}/report/pdf", headers=headers)
            assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-"), pdf.text[:200]
            wallet = client.get("/tokens/me", headers=headers).json()
            assert (wallet["balance"], wallet["reserved"]) == (90, 0), wallet
            history = client.get("/tokens/history", headers=headers).json()["items"]
            commits = [item for item in history if item["type"] == "commit"]
            assert len(commits) == 1 and commits[0]["assessment_id"] == assessment_id
            assert commits[0]["report_id"] == report["id"]
            assert client.get(f"/assessments/{assessment_id}/report", headers=headers).status_code == 200
            assert client.get("/tokens/me", headers=headers).json()["balance"] == 90
            print("PASS real DVWA lab: SQLi and XSS verifier-confirmed findings")
            print("PASS assessment/report/PDF persistence and one 10-token debit")
            print("PASS duplicate request and report reopen did not debit again")
            print("Assessment ID:", assessment_id)


if __name__ == "__main__":
    main()
