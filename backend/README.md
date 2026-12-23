# Sentinel AI backend

This is the reusable FastAPI assessment and token service. It runs without the
React demonstration frontend. It stores wallets, reservations, assessments,
processing events, report snapshots and PDFs in one SQLite database. Reports
created through `POST /assessments` settle their token reservation in the same
transaction that saves the report.

## Run

Install `requirements.txt` in a Python virtual environment. Set independent
`JWT_SECRET` and `SERVICE_API_KEY` values of at least 32 characters, then run:

```powershell
$env:DATABASE_PATH = "$PWD\data\tokens.db"
$env:JWT_SECRET = "replace-with-a-long-random-jwt-secret"
$env:SERVICE_API_KEY = "replace-with-a-different-long-service-key"
$env:DEMO_MODE = "false"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The OpenAPI schema is at `/openapi.json` and Swagger UI is at `/docs`.
`DATABASE_PATH` points to a persistent SQLite file. `RESEARCH_RESULTS_DIR`
points to the original research results for read-only analysis. When compatible
completed evidence is missing, report analysis is rejected before charging.
`DEMO_MODE` defaults to false and should remain false for normal assessments.

Live Assessment is optional and restricted to an isolated DVWA lab at
`http://127.0.0.1:8081`. Install `requirements-live.txt` and a Playwright
browser, set `LIVE_ASSESSMENT_ENABLED=true`, and start the isolated lab described
in the project README. Probe logs remain in this backend's `data/live-logs`.
The original research project is never written by the live adapter.
Set `LIVE_LAB_ROOT` to the original `waf_rl_demo` directory if it is not beside
the demonstration project. The local live check uses DVWA's deliberately
vulnerable `low` security level. After the lab's first database setup, run
`python tests/run_live_lab_check.py` for a disposable-database API check with
real SQLi and XSS verifier observations, report/PDF persistence and one debit.

## Test

Install `requirements-dev.txt`, then run `python -m pytest -q`. The tests cover
pricing, token accounting, evidence validation, assessment processing,
idempotency, ownership, saved PDF downloads, migration and failure release.
`tests/run_live_security_smoke.py` runs local HTTP API checks against a separate
test database.

The backend handover ZIP also contains `API_DOCUMENTATION.md`,
`INTEGRATION_GUIDE.md`, `BUSINESS_MODEL.md`, `SECURITY_TEST_REPORT.md`,
and the Postman collection.

