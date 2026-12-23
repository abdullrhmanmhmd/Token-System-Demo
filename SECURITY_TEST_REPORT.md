# Verification and local security test report

## Verified in this delivery

| Area | Result | Evidence |
| --- | --- | --- |
| Previous backend automated tests | **30 passed before PPO integration** | `backend/tests/test_api.py`, `test_assessments.py`, `test_evidence.py`, `test_live_assessment.py`. These establish the earlier ledger/report behavior; a new PPO test run is reported separately below. |
| Extracted backend handover ZIP | **29 passed, 1 skipped** | `verify-backend-package.py` extracted the package outside the project and ran its tests. The one skip is the check requiring original research files, which are deliberately excluded from the ZIP. |
| Windows startup readiness | **Passed** | `start-windows.ps1 -SmokeTest` reached the API health endpoint and prebuilt website on loopback after waiting for readiness. |
| SQLite migration | **Passed** | Existing database integrity checked before and after migration; 1 user, 76-token balance, 4 legacy commits retained. Backup: `backend/data/backups/tokens-pre-assessments-20261221T150244Z.db`. |
| Research assessment API flow | **Passed with local test client** | SQLi-only job completed from actual available evidence; report showed 100 cases, 0 blocked, 20 verified observations; PDF generated; new 100-token user ended with 94. |
| Previous fixed-probe DVWA check | **Passed before PPO integration** | The earlier low-security implementation used a fixed SQLi and XSS probe, with no model inference. Its verified observations and 10-token charge do **not** establish that the new PPO workflow ran. |
| Previous frontend live check | **Passed before PPO integration** | `frontend/tests/local_live_e2e.py` exercised the earlier fixed-probe mode. Its screenshot is a historical preview, not proof of PPO inference. |
| Saved PPO bundle load/readiness | **Passed in isolated CPU smoke** | All three `model_runs/supported_4x_seed42` ZIPs loaded with `PPO.load(..., device="cpu")`; deterministic `predict` returned in-range actions for their recorded observation and action spaces. This smoke does not prove inference ran inside an assessment job. |
| Loopback HTTP security smoke | **20/20 passed** | `backend/tests/run_live_security_smoke.py` checked token pricing, authorization, idempotency, insufficient balance, CORS, failure release and report path handling. |

The backend tests cover server-side pricing, empty/duplicate/unknown category validation, registration and wallet persistence, token holds and release, idempotency and changed-payload conflict, service-key authorization, cross-user isolation, insufficient balance, reservation expiration, concurrent requests, historical report curation, demo-mode guard, research source discovery and validation, selected-category report counts, failure release, saved report/PDF persistence, retry behavior, atomic report-plus-debit rollback, restart recovery, cancellation, legacy migration, local-target restriction and live verification failure. These are code-level and local API tests, not evidence that a public deployment is secure.

The loopback billing smoke runner checks the original token endpoints; the separate `run_live_lab_check.py` exercises the new assessment workflow against real DVWA. The latter uses a disposable database, so the existing 76-token account is unchanged.

## Reproduce the checks

```powershell
cd D:\grad\Token-System-Demo\backend
.\.venv\Scripts\python -m pytest -q
```

For a local startup check from the project root:

```powershell
cd D:\grad\Token-System-Demo
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-windows.ps1 -SmokeTest
```

To repeat the **actual** optional DVWA lab test, start Docker Desktop, then run `docker compose -f docker-compose.live.yml up -d --build`. On the first run, open `http://127.0.0.1:8081/setup.php` and select **Create / Reset Database**. From `backend/`, run `.\.venv\Scripts\python tests\run_live_lab_check.py`. It checks `live.available=true`, starts a two-category live job, polls persisted stages, validates two verifier-confirmed findings, downloads the saved PDF, checks the 100→90 balance, verifies the linked commit, and proves duplicate/reopen calls make no additional debit. Playwright needs a supported browser; Chrome worked as the fallback when Edge launch failed.

The built React site was also checked in Chrome with `..\backend\.venv\Scripts\python.exe tests\local_live_e2e.py` from `frontend/` after lab setup. It uses its own disposable database and leaves the existing wallet untouched.

## Scope and limits

The PPO Live Assessment path is restricted to the dedicated loopback DVWA lab and the saved `model_runs/supported_4x_seed42` policies. It uses DVWA security `high`, matching training metadata, while limiting the evaluation to four or six logical requests. The earlier low-security fixed-probe check was a different test setting and does not validate PPO behavior. Original model, payload and verifier files remain read-only; new per-job traces and target logs stay inside this project's `backend/data/`. A reported observation requires verifier evidence and refers only to that local test case. The historical research report uses aggregate completed results and never sends new probes. Neither path claims a unique vulnerability count, numeric risk score, or security posture for another target.

The tests do not cover a public website, reverse proxy, OS, deployment secrets, dependency supply chain, resource exhaustion, the teammate's future auth or balance integration, or a full manual penetration test. Before any production deployment, retest the team's authentication adapter, balance migration, HTTPS proxy, access controls, backup recovery, request limits and operational monitoring. The local demo login is not a production identity provider.

