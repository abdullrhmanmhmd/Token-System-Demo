# Integrating the backend with the team's website

The handover unit is `backend/`, a reusable FastAPI service. The React site in `frontend/` is a replaceable demonstration client. The teammate can call the HTTP API from their existing frontend or through their own website backend. The token and assessment service keeps its own persistent jobs, report snapshots, PDFs, reservations and history.

## 1. Run and configure the service

Install `backend/requirements.txt` and start `python -m uvicorn app.main:app` with `backend/` as the working directory. For the optional PPO Live Assessment mode, install the live and PPO dependencies in the Python environment specified by the backend, then start the separate local lab. Keep the API at one Uvicorn worker process with the current in-process assessment queue; scaling to multiple processes requires a shared worker queue and distributed job ownership.

| Variable | Purpose |
| --- | --- |
| `DATABASE_PATH` | Persistent SQLite file for users, wallets, reservations, transactions, assessments, stage events, JSON reports and PDFs. Back it up. |
| `JWT_SECRET` | At least 32 characters for the included local demo JWT. Replace/retire when adopting the team's identity system. |
| `SERVICE_API_KEY` | At least 32 characters, held only by trusted services for *independent* token reservation settlement. |
| `RESEARCH_RESULTS_DIR` | Read-only original research `results` directory. Required for research mode; the scanner searches it and its `model_metrics` child. |
| `CORS_ORIGINS` | Exact browser origins if the browser calls the API directly. A same-origin proxy is also possible. |
| `DEMO_MODE` | `false` normally. `true` enables legacy billing-only simulator routes. |
| `LIVE_ASSESSMENT_ENABLED` | `false` by default; the Windows local start sets `true`. |
| `LIVE_DVWA_BASE_URL` | Strictly `http://127.0.0.1:8081` or localhost equivalent. No public target can be configured. |
| `LIVE_LAB_ROOT` | Path to the original `waf_rl_demo` folder containing the read-only verifier at `env/dvwa_session.py` and `payloads/expectations.json`. |
| `LIVE_LOG_DIR` | Local logs inside this project's `backend/data`. |
| `DVWA_USERNAME`, `DVWA_PASSWORD` | Credentials for the isolated local DVWA lab only. |

`DATABASE_PATH` is a file for this schema, not a connection string for an arbitrary existing balance database. `backend/app/db.py:init_db` handles the app's tables and migrations. The original source project must be mounted read-only. The backend-only ZIP excludes the original research data and demo frontend; configure `RESEARCH_RESULTS_DIR` in the teammate's deployment. Live mode loads the original trained PPO bundle, its saved payload/expectation snapshot and verifier code in read-only fashion. It requires Stable Baselines3/PyTorch, Playwright/browser support and the separate Docker lab. Research mode and the rest of the token API do not require a running lab or PPO runtime.

Deploy behind HTTPS and restrict API origins. CORS controls browser behavior, not authorization. Protect the SQLite file, secrets and backups. The normal Compose stack provides research mode but disables live mode because loopback inside the API container does not point to the Windows-host lab.

For a fresh local lab, run `docker compose -f docker-compose.live.yml up -d --build`, visit `http://127.0.0.1:8081/setup.php` and choose **Create / Reset Database**, then check `GET /assessments/evidence` for both lab and model readiness. XSS verification needs a Playwright-supported browser; Chrome worked as a fallback where Edge did not. The PPO run uses DVWA security `high` to match the selected bundle's metadata. The earlier low-security, fixed-probe result is unrelated to PPO inference. A live job executes at most four logical requests for one expert, or six for the two-category hierarchy with explicit per-category expert coverage. Use the current `backend/tests/run_live_lab_check.py` and `SECURITY_TEST_REPORT.md` to verify its end-to-end outcome.

Set `LIVE_LAB_ROOT` to the original `waf_rl_demo` directory when deploying the backend-only ZIP outside this workspace. Its default is `../../waf_rl_demo` relative to `backend/`, which resolves to `D:\grad\waf_rl_demo` in the demonstration layout. Keep the selected `model_runs/supported_4x_seed42` bundle with its own `payloads/` snapshot intact; action indices must never be remapped to a different corpus. The backend-only ZIP itself does not contain the original models, verifier, research evidence or the separate root-level lab Compose file.

## 2. Connect the existing frontend

The team's frontend should use these calls and keep the returned IDs:

1. Authenticate the user in the website's existing system and present a credential the assessment API can validate.
2. Read `GET /tokens/pricing`, `GET /tokens/me` and `GET /assessments/evidence`. Enable Live Assessment only when both the local lab and selected model bundle report ready. Disable unavailable research categories based on the returned catalog.
3. Use `POST /tokens/estimate` when the selection changes. Display the API's `cost`; there is no client-supplied charge amount.
4. Start a real operation with `POST /assessments` and `{categories,mode,idempotency_key}`. Generate one key for that intended operation and keep it for retries; save the returned `id`. This call creates the job and token hold together. Do **not** call `/tokens/reserve` separately for this built-in assessment workflow.
5. Poll `GET /assessments/{id}/status` until `COMPLETED`, `FAILED` or `CANCELLED`. The live events include model loading, inference, local evaluation, verification, report creation and settlement in the order recorded by the backend. Preserve the returned ID across refreshes. Offer `POST /assessments/{id}/cancel` while the worker can still honor cancellation.
6. On completion, fetch `GET /assessments/{id}/report` and offer `GET /assessments/{id}/report/pdf`. Refresh `/tokens/me` and `/tokens/history`. Show `original_experiment_at` separately from report `generated_at` for research mode. For live mode, label actual DVWA security, model hashes, decision counts, executed request count and verification method. On failure/cancellation, show the reason, released hold and **zero tokens charged**, even though the estimated cost was 6 or 10.
7. Use `GET /assessments` for the user's report history. Keep the old `GET /reports` Research Analytics view separate from customer assessment reports.

The browser can call the API directly with a bearer credential or call the website backend, which then calls this API. The browser must never see `SERVICE_API_KEY` or any database credential. It must never claim that a historical observation is a new vulnerability. The report JSON has an explicit evidence kind and source date to support accurate labels.

## 3. Connect existing authentication

The demo endpoints `POST /auth/register` and `POST /auth/login` are in `backend/app/main.py`. The identity adapter is `backend/app/security.py:get_current_user`. Replace that dependency so it validates the website's actual signed token or server-side session and returns the verified, immutable website user ID as a string. For JWT, check signature, allowed algorithm, issuer, audience and expiry. For a session, check it against the trusted session store or gateway. Never trust a browser-supplied `user_id` or unsigned identity header.

The local `users.id` is the foreign key in wallet, assessment, report and history tables. Provision an external user and wallet once, inside a trusted transaction, using the actual website user ID. If the website already has balances, migrate the real balance as described below; do not award the demo 100 tokens automatically. Illustrative adapter code:

```python
from app.db import transaction, utc_now
from app.ledger import ensure_wallet

# verified_user_id comes from the site's verified identity/session.
with transaction(request.app.state.settings.database_path) as connection:
    connection.execute(
        """INSERT OR IGNORE INTO users(id,email,password_hash,auth_source,created_at)
           VALUES(?,NULL,NULL,'external',?)""",
        (verified_user_id, utc_now()),
    )
    ensure_wallet(
        connection,
        verified_user_id,
        initial_balance=starting_balance,  # trusted migration/onboarding value
    )
return verified_user_id
```

`ensure_wallet` provisions only if absent. It does not synchronize subsequent website balance changes. Disable the demo auth routes after integrating real identity. `Settings.from_env` still requires `JWT_SECRET` until the demo JWT functionality and validation are removed; keep a long configured value or revise that code and its tests during integration.

## 4. Use one authoritative balance store

**Option A — migrate balances into this ledger.** Map each existing website account to a stable `users.id`, insert a wallet with its actual starting balance, and reconcile user counts and total balances before cutover. Then the website reads `GET /tokens/me` and stops writing its old balance column. New credits or purchases need an audited credit endpoint or controlled ledger operation; do not edit `wallets.balance` ad hoc.

**Option B — adapt the ledger to the team's existing database.** Move or map `users`, `wallets`, `reservations`, `operation_receipts`, `token_transactions`, `assessments`, `assessment_events` and `assessment_reports` into one transactional database. Adapt `backend/app/db.py`, `backend/app/ledger.py` and `backend/app/assessments.py` together. Preserve `BEGIN IMMEDIATE`/conditional updates or equivalent row locks, unique idempotency constraints, user ownership checks, and the single transaction that stores the report and commits its debit. If the existing store is PostgreSQL, convert all relevant SQL and transactions; do not reserve in SQLite and debit a separate balance database.

Either way, migrate the existing demo database only if the teammate wants those accounts. The current local demo user has 76 tokens and four historical billing-only commits. Those legacy rows have no assessment/report ID and must stay labeled as legacy. A safety backup was made at `backend/data/backups/tokens-pre-assessments-20261221T150244Z.db` before adding the assessment tables.

## 5. If the team has its own assessment worker

The integrated `POST /assessments` path already validates evidence, reserves tokens, records stages, saves report/PDF and settles atomically. Prefer it for this service's research and isolated live modes.

If the team later executes different assessment jobs, it can use the separate ledger contract: the authenticated user calls `POST /tokens/reserve`; the team's trusted worker stores `reservation_id` and calls `POST /tokens/commit` on a completed report or `POST /tokens/release` on failure/cancellation with `X-Service-Key`. Keep settlement idempotency keys and report IDs stable across retries. This independent ledger path does not automatically create `/assessments` records or reports. Assessment-managed reservations reject direct commit/release to protect the report-to-charge invariant.

## 6. Verification before handover

- Confirm the teammate's token/session verifier maps to the correct stable user ID, and users cannot read each other's assessment, report, wallet or history.
- Reconcile migrated balances and test parallel reservations, insufficient funds, duplicate calls, cancellation, source change/failure and report-plus-debit atomicity.
- Verify the read-only evidence directory and validate the chosen source shown by `GET /assessments/evidence`.
- Keep `DEMO_MODE=false` and service secrets on the server. If enabling live mode, prove the isolated lab is reachable on loopback and verify its end-to-end output locally before demonstrating it.
- Run `python -m pytest -q` in `backend/`, import the Postman collection, and inspect FastAPI `/docs`. Rebuild `Token-System-Backend-Handover.zip` with `python package-backend.py` and verify extraction with `python verify-backend-package.py`.

