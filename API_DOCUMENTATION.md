# Sentinel AI API documentation

Local base URL: `http://localhost:8000`. FastAPI publishes interactive Swagger UI at [`/docs`](http://localhost:8000/docs) and OpenAPI JSON at [`/openapi.json`](http://localhost:8000/openapi.json). All request/response examples below are JSON unless stated otherwise. The reusable API lives in `backend/`; the React site is a client only.

## Identity, keys, and errors

The local demonstration provides `POST /auth/register` and `POST /auth/login`. Both accept `{"email":"student@example.test","password":"long-password"}` and return `{"access_token":"...","token_type":"bearer"}`. Registration creates one persistent 100-token wallet. Send `Authorization: Bearer <access_token>` for all user data and assessment routes. `GET /tokens/pricing` and `POST /tokens/estimate` are public.

`POST /tokens/commit` and `POST /tokens/release` require `X-Service-Key` and are for a trusted backend only. Never put that key into a browser bundle, mobile app, public Postman collection, or client-side storage. They settle independent token reservations; assessment-linked reservations are managed by the assessment workflow and reject separate settlement. The normal Windows and Compose startups set `DEMO_MODE=false`, so old billing-only `/demo/*` routes return 404.

Validation errors use FastAPI/Pydantic's `detail` and usually return 422. Domain errors return `{"error":{"code":"...","message":"..."}}`. Useful status codes: 401 for missing or invalid identity, 403 for service credential failure, 404 for an absent or unowned assessment, 409 for insufficient balance, idempotency conflict or unavailable report, and 503 for disabled/unavailable live mode.

## Prices, wallet, and direct ledger API

| Method and path | Request | Result |
| --- | --- | --- |
| `GET /tokens/pricing` | None | `{base_cost:2,category_cost:4,categories:[{id,label,description}]}`; IDs `sqli`, `xss`. |
| `POST /tokens/estimate` | `{categories:["sqli","xss"]}` | `{categories,base_cost,category_cost,cost}`. Empty array costs 0; one category 6; both 10. |
| `GET /tokens/me` | Bearer | `{user_id,balance,reserved,available,total_spent,completed_transactions,released_reservations}`. `available=balance-reserved`. |
| `POST /tokens/reserve` | Bearer; `{categories:["sqli"],idempotency_key:"stable-operation-key"}` | `{reservation_id,status,cost,categories,created_at,expires_at}`. For external workers using the token ledger separately. Empty array creates a zero-cost reservation. |
| `POST /tokens/commit` | Service key; `{reservation_id,idempotency_key,report_id}` | `{reservation_id,status:"committed",cost,report_id}`; trusted, independent reservations only. |
| `POST /tokens/release` | Service key; `{reservation_id,idempotency_key}` | `{reservation_id,status:"released",cost,report_id:null}`; trusted, independent reservations only. |
| `GET /tokens/history` | Bearer; `limit` 1–200 (default 100), `offset` ≥0 | `{items,total,next_offset}`. Item fields include `id,type,amount,reserved_delta,balance_after,available_after,reservation_id,report_id,assessment_id,categories,legacy_billing_demo,created_at`. |

Category arrays are normalized and duplicate/unknown values are rejected. The server calculates every price. Use a fresh 8–128-character key (letters, numbers, `.`, `_`, `:`, `-`) for each new logical operation and the same key only for retries. Concurrent holds cannot exceed the available balance. A reserve retry returns its original reservation with the *current* status. Settlement retries with the same key and payload return the recorded result; incompatible reuse returns 409.

## Assessment and saved-report workflow

| Method and path | Request | Response |
| --- | --- | --- |
| `GET /assessments/evidence` | Bearer | `{environment,assessment_mode,categories:[{id,label,description,available,evidence_count,experiment_at,source_file}],live:{enabled,available,target_label,security_level,reason}}`. |
| `POST /assessments` | Bearer; `{categories:["sqli"],mode:"research",idempotency_key:"unique-key"}` | **202** and an assessment object. Mode is `research` or `live`; default `research`. At least one category required. Creates a persistent job and holds its authoritative token cost. |
| `GET /assessments` | Bearer; `limit` 1–200 (default 50), `offset` ≥0 | `{items,total,next_offset}` for the authenticated user. |
| `GET /assessments/{id}` | Bearer | One owned assessment object. |
| `GET /assessments/{id}/status` | Bearer | Same object plus `events:[{stage,at,detail}]`, ordered by persistence time. Poll until a terminal status. |
| `GET /assessments/{id}/report` | Bearer | Saved report JSON, available only when `COMPLETED`. |
| `GET /assessments/{id}/report/pdf` | Bearer | Saved `application/pdf` attachment, available only when `COMPLETED`. |
| `POST /assessments/{id}/cancel` | Bearer | Cancels a pending/processing owned job and releases any active hold. Repeated cancellation is safe; completed/failed jobs cannot be cancelled. |

An assessment object has `id,user_id,categories,mode,environment,evidence_source,original_experiment_at,started_at,completed_at,processing_duration_ms,token_cost,reservation_id,status,stage,report_id,error_detail,created_at`. `status` is `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED` or `CANCELLED`. Stages are recorded when work actually happens; they are not timed animation. They include validation, token reservation, evidence loading, selected-category analysis, findings validation, supported-metric calculation, report generation, transaction completion and a terminal stage. A live job uses `LOADING_LIVE_EVIDENCE` at the load stage. Short research jobs can complete between two polls.

**Recommended client sequence:** authenticate; load `/tokens/pricing`, `/tokens/me` and `/assessments/evidence`; estimate as selection changes; submit `POST /assessments` once; retain the returned `id`; poll `/status`; on `COMPLETED` fetch `/report` and PDF, then refresh wallet/history. On `FAILED` or `CANCELLED`, refresh wallet to show the released hold. Retrying the same assessment request key and same category/mode payload returns the same job, including its current status. Reusing the key with different mode/categories returns `IDEMPOTENCY_CONFLICT`.

A report contains `id,assessment_id,title,mode,environment,selected_categories,evidence,generated_at,processing_duration_ms,tokens_spent,executive_summary,metrics,category_breakdown,findings,risk,recommendations,notes`. `evidence` records `kind` (`historical_research` or `live_dvwa`), `source_file`, `source_sha256`, `experiment_at`, `target_label` and `security_level` (the latter is populated for live reports). The supported metrics are `total_test_cases,blocked,unblocked,verified_observations,inconclusive,errors,protection_coverage_percent`. Category breakdowns include the selected category ID, label, request count, blocked/unblocked counts, success-evidence observations, inconclusive/errors and coverage. A finding includes category, title, evidence type, verified-observation count and summary. `risk.severity` is `Insufficient evidence` and `risk.score` is `null` when source data cannot justify a risk rating. A saved report and PDF are read from the database on reopen; they are not regenerated from changed source files.

### Research evidence

Research mode discovers completed compatible results under `RESEARCH_RESULTS_DIR` and its `model_metrics` child directory. The scanner checks schema/version, high-security setup, full SQLi/XSS corpus coverage, matching training/payload/model hashes and complete outcome partitions. It excludes smoke, filtered, deterministic, inconsistent and legacy runs. The currently selected `model_metrics/subpolicies_seed44.json` was completed on **2026-11-28 15:20:36 UTC**. Each category has 100 recorded cases. SQLi has 0 WAF-blocked and 20 verified success-evidence observations; XSS has 11 WAF-blocked and 56 verified success-evidence observations. The remaining recorded outcomes are inconclusive: 80 SQLi and 33 XSS. Combined selection has 200 cases, 11 blocked, 76 verified observations and 113 inconclusive outcomes. These are source-specific historical observations, not newly executed attacks or unique vulnerability counts. `generated_at` is the new report's time; `evidence.experiment_at` is the historical experiment's time. No raw payload or trace is returned.

### Optional local Live Assessment

Live mode runs new inference with the saved Stable Baselines3 PPO bundle at `model_runs/supported_4x_seed42`. The API checks model metadata, file hashes, action-space sizes and the intended local DVWA/WAF target before reserving tokens. It cannot accept an arbitrary target URL from the request. A one-category job uses only that category's expert and up to four logical evaluation requests. A two-category job uses four master-led decisions, each delegated to the selected expert, plus one separately labeled expert-only coverage step for SQLi and XSS. The six-request cap is smaller than the original research evaluation. Both training and this PPO demonstration use DVWA security `high`; the earlier fixed-probe website check used `low` and is not evidence of PPO behavior.

The exact saved model and payload hashes, observation definitions and action mapping from the original evaluator are documented in the README's **Original PPO inference contract** section. The configured model bundle is an existing research artifact; this service does not retrain it.

Each selected action index maps to the corresponding line of the bundle's saved category payload file. The original `DVWASession` sends the request through the local ModSecurity/OWASP CRS WAF and its verifier checks correlated target evidence or real browser XSS execution. A request that passes the WAF is not automatically a finding. Developer traces are isolated per assessment and show policy names, action indices, responses and verifier results; customer report JSON and PDF omit raw payloads. Findings refer to verified observations, not unique vulnerabilities or a general risk score. The separate lab runs with `docker compose -f docker-compose.live.yml up -d --build`; the Windows script enables live mode. The ordinary `docker-compose.yml` API container disables it because container loopback is not the Windows host lab.

For a new lab container, open `http://127.0.0.1:8081/setup.php` and select **Create / Reset Database** before running an assessment. XSS verification requires a Playwright-supported browser. Chrome worked locally as a fallback after Edge failed. `backend/tests/run_live_lab_check.py` is the manual end-to-end check; inspect its current assertions and the verification report before interpreting its result as PPO evidence.

## Other endpoints

`GET /reports` and `GET /reports/{report_id}` expose separate **Research Analytics** policy comparisons read-only. They do not represent customer assessment jobs, do not create charges, and do not return raw attack payloads. `GET /health` returns `{"status":"ok"}`.

For a manual API walkthrough, import `Token-System-Demo.postman_collection.json`. Its first folder registers an account, creates a research assessment, polls its status and retrieves the saved report. The optional live folder should be used only after starting the isolated local lab.

