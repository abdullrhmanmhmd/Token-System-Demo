# Sentinel AI Security Assessment Platform

A graduation project demonstration with two independent parts: `backend/` is the reusable FastAPI service, and `frontend/` is a replaceable React/Tailwind presentation. The service authenticates a user, prices and reserves an assessment, analyzes available evidence or runs a bounded test in an isolated local lab, saves a report and PDF, and charges tokens only when that report is completed.

The source projects `D:\grad\rl-risk-api.zip` and `D:\grad\waf_rl_demo` are inputs. This project does not write to either of them. Research results are read from the original project; local live-test logs and the persistent database stay under `backend/data/`.

## Open the website on Windows

Install Python 3.11 or newer. The included prebuilt website requires no Node.js or pnpm. Open **PowerShell** and run:

```powershell
cd D:\grad\Token-System-Demo
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-windows.ps1
```

Open [http://localhost:5173](http://localhost:5173). The API's [Swagger UI](http://localhost:8000/docs) shows interactive endpoint documentation. Keep the PowerShell window open while using the site; Ctrl+C stops both servers. The bypass setting applies only to this PowerShell process. The script creates a Python virtual environment, installs dependencies, serves the compiled frontend from `frontend/dist`, and uses persistent `backend/data/tokens.db`. For frontend live reload, install Node.js 22+ and pnpm and add `-DevFrontend` to the command.

Register a **new** demo account for 100 starting tokens. Existing accounts retain their own balances and history. The carried-forward local database has a demo user with 76 tokens and four older billing-only commits; those entries are marked as legacy and have no assessment report. A pre-migration backup is at `backend/data/backups/tokens-pre-assessments-20261221T150244Z.db`. Do not present those old charges as completed assessments.

## Choose an assessment mode

**Research Evidence Analysis** works with completed evidence already present at `D:\grad\waf_rl_demo\results`. Select SQL injection (`sqli`), cross-site scripting (`xss`), or both. The API discovers and validates compatible full-run evidence; the current selected source is `model_metrics/subpolicies_seed44.json` from an experiment completed **2026-11-28 15:20:36 UTC**. Its selected-category request outcomes are:

| Category | Recorded test cases | WAF-blocked | Verified success-evidence observations | Inconclusive |
| --- | ---: | ---: | ---: | ---: |
| SQL injection | 100 | 0 | 20 | 80 |
| XSS | 100 | 11 | 56 | 33 |

These are historical observations from a local DVWA experiment, not fresh attacks or counts of unique vulnerabilities. A newly generated report has its own generation date, separate from the original experiment date. Its risk severity and numeric score remain unassigned when the evidence cannot justify them. The existing `/reports` routes and **Research Analytics** page show separate historical policy comparisons. They are not customer assessment reports.

### Original PPO inference contract

The research evaluator in `D:\grad\waf_rl_demo\train\evaluate.py` loads saved Stable Baselines3 PPO policies with `PPO.load`. Each expert receives the four-value observation from `SubPolicyEnv` (previous block, previous verified success, episode time remaining, and previous payload index); its discrete action indexes a line in that model bundle's saved category payload file. In the hierarchical workflow, `MasterEnv` receives five values (the two categories' mean rewards, their selection shares, and time remaining). A master action chooses SQLi or XSS, then the corresponding expert selects the payload. The original `DVWASession` sends the request through the local WAF and its verifier checks correlated target output or browser execution. The model bundle's training metadata and payload/expectation hashes are checked before inference so the action indices keep their trained meaning.

The bounded live demonstration selects the existing `D:\grad\waf_rl_demo\model_runs\supported_4x_seed42` bundle named by `results/model_metrics/supported_selection.json`. It passes the original project's `training_compatibility` check against its own saved snapshot. The SQLi expert has 15 actions and the XSS expert 49; the action order comes only from that bundle's payload files. Metadata records Stable Baselines3 PPO 2.9.0, seed 42, `dvwa-output-logs-v4` verification, and DVWA security `high` during training. Its SHA-256 values are:

| Bundle file | SHA-256 |
| --- | --- |
| `master_policy.zip` | `4e8a4153af1ddd58f797a2bc58173d18f579a07a86aacc84ab94e488bbd2b982` |
| `subpolicy_sqli.zip` | `488fa6fd59a9453b56615273b498010a6f6a0b271cba79b8b25f559004961790` |
| `subpolicy_xss.zip` | `4d7f12ec918e2e017fa8477979ac659c847b697f2235e35a4e3d80dc94ba898e` |
| `payloads/sqli.txt` | `8fa25e2aafe8d29619cbca1feae871a69eff4f715e8d7f6ca2c50981e65f5dab` |
| `payloads/xss.txt` | `4a9d0e2ada7d3c6e1687822d967c0838a4572bc6d4c6dffa059ba10e4bc35ef5` |
| `payloads/expectations.json` | `bc2d590e5f1361780eda73179733d78e7f93e9cdd6d1a77afdd82e7a708b6af4` |
| `training_metadata.json` | `d369c4e0d04de513fe5d79fc6d08367c68640c46697ddaa2c84a35f3946e179d` |

The previous website fixed-probe mode used DVWA security `low`. The PPO demonstration uses `high` to match this bundle's training setting. It has a smaller request budget than the original evaluation, so its outcomes are a new bounded assessment rather than a reproduction of that experiment.

**Live Assessment** runs new inference with the saved PPO policies for each job and sends their selected actions only to the isolated DVWA lab at `127.0.0.1:8081`. It is optional and starts only when the user selects it and starts an assessment. To prepare the lab, start Docker Desktop, then run from the project root:

```powershell
docker compose -f docker-compose.live.yml up -d --build
```

The Windows script enables local live mode, and the assessment screen shows lab and model readiness. The lab exposes its WAF only on loopback. The PPO path targets that local lab with DVWA security **high**, matching the selected bundle's training metadata. A single category uses its trained expert for up to four logical evaluation requests. Selecting both uses four master-led steps and one explicit expert-only coverage step for each category, for six requests total; those coverage steps are labeled separately and do not pretend to be master decisions. A per-job developer trace records the policy, action index, target response and verifier outcome. Customer reports omit raw payloads and sensitive traces. This bounded assessment does not scan arbitrary sites or claim a complete penetration test. Stop the lab with `docker compose -f docker-compose.live.yml down`.

The lab Compose file declares ModSecurity with OWASP CRS, rule engine `on`, paranoia level `1`, blocking paranoia level `1`, inbound anomaly threshold `25`, and outbound threshold `4`. These are configuration declarations; a report must distinguish them from any runtime observation the backend actually verifies.

On the first lab start, open [DVWA setup](http://127.0.0.1:8081/setup.php) and select **Create / Reset Database**. Then start the website with the Windows command above, or refresh its assessment page if it is already open. XSS verification needs a Playwright-supported browser; Chrome launched locally as a fallback when Edge did not.

## Token and report flow

New demo accounts start with 100 tokens. Pricing is calculated on the server: 2 base tokens plus 4 per selected category. One category costs 6, two cost 10, and an empty selection previews at 0 but cannot start an assessment. Duplicate categories are rejected.

Starting an assessment atomically creates a persistent job and a token hold. The backend records actual processing stages, validates selected evidence, saves a JSON report and PDF, then commits the charge in the same transaction as report completion. Failure or cancellation releases the hold. Repeating the same idempotency key for the same request returns the same job. Wallet, history, assessment history, reports, and PDF remain available after restart. Legacy billing-only operations remain in history without invented reports.

## Project layout

```text
Token-System-Demo/
  backend/                          reusable API, SQLite migrations, tests, Dockerfile
  frontend/                         standalone React/Tailwind demo website
  docker-compose.yml                API + website; research mode
  docker-compose.live.yml           optional isolated local DVWA + WAF lab
  start-windows.ps1                 default prebuilt-site Windows start
  Token-System-Backend-Handover.zip backend-only handover package
  API_DOCUMENTATION.md             endpoint contract and response examples
  INTEGRATION_GUIDE.md             teammate auth, balance and frontend adapters
  BUSINESS_MODEL.md                pricing and settlement model
  DISCUSSION_AR.md                 Arabic discussion and five-minute walkthrough
  SECURITY_TEST_REPORT.md          verification scope and limits
  Token-System-Demo.postman_collection.json
```

## Docker and development

The main Compose stack expects the original results directory beside this project. Copy `.env.example` to `.env` and set independent random `JWT_SECRET` and `SERVICE_API_KEY` values of at least 32 characters, then run `docker compose up --build`. This stack sets `LIVE_ASSESSMENT_ENABLED=false` because a container's loopback address is different from the Windows host. Use the Windows start plus the separate lab Compose for the local Live Assessment demonstration.

For development, run `pnpm install --frozen-lockfile` and `pnpm dev` in `frontend/`, or use the Windows script with `-DevFrontend`. The API can run independently with `python -m uvicorn app.main:app` from `backend/` after installing `requirements.txt` and configuring the environment variables in the integration guide.

## Verify and hand over

```powershell
cd D:\grad\Token-System-Demo\backend
.\.venv\Scripts\python -m pytest -q
```

The previous backend suite passed 30 tests and the loopback API security smoke passed 20/20 checks before PPO integration. Its earlier real DVWA result came from fixed probes, so it does not establish PPO inference. The new PPO test and end-to-end results are recorded separately in [SECURITY_TEST_REPORT.md](SECURITY_TEST_REPORT.md). Run the backend lab check after starting and initializing the lab:

```powershell
cd D:\grad\Token-System-Demo\backend
.\.venv\Scripts\python tests\run_live_lab_check.py
```

See [SECURITY_TEST_REPORT.md](SECURITY_TEST_REPORT.md) for exact coverage and limits. Import the [Postman collection](Token-System-Demo.postman_collection.json) to create and inspect a real research or local live assessment through the API.

The teammate receives `backend/` and [Token-System-Backend-Handover.zip](Token-System-Backend-Handover.zip); `frontend/` is only this demonstration client. The handover needs a configured read-only research results path for research mode. Optional live mode additionally needs the local lab and its verifier dependency as explained in [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md). Rebuild and verify the ZIP with `python package-backend.py` and `python verify-backend-package.py` from the project root.

