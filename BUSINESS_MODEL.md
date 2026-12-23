# Token business model

Sentinel AI charges a defined internal token amount for each completed assessment report. Tokens in this graduation demonstration are usage units, not money or a payment processor. No exchange rate, subscription price, or actual operating margin is claimed.

## Price and entitlement

| Selected categories | Server calculation | Cost to complete |
| --- | ---: | ---: |
| None | No assessment | 0 tokens |
| One | 2 base + 1 × 4 | 6 tokens |
| Two | 2 base + 2 × 4 | 10 tokens |

A newly registered demo user receives 100 tokens once. The pricing endpoint is authoritative; the website may preview a cost but cannot submit a price. The API rejects duplicate or unknown categories. An empty selection has a zero-cost preview, but `POST /assessments` requires at least one category. Existing users retain their persisted balances; a restart does not refill tokens.

## What a customer receives

A successful request produces a persisted assessment record, processing history, JSON report, and downloadable PDF. Research mode analyzes chosen categories from validated completed local DVWA evidence. Live mode, when explicitly enabled and ready, runs new inference with the selected existing PPO policies and uses their actions for a bounded evaluation against the isolated local DVWA/WAF lab. One category runs its expert within a four-request budget; both categories use a six-request budget with master-led choices and clearly labeled expert-only coverage steps. The charge depends on the selected categories, not the number of probes or findings. A report identifies the evidence source and date, the policies and model hashes, selected categories, supported request counts, verifier outcomes, recommendations, and the report generation date. A verified observation is not automatically a distinct vulnerability. The available evidence does not support a numeric risk score or severity.

The older `/reports` Research Analytics views compare historical policies independently of paid assessments. Reading them does not charge tokens. Older billing-only history entries are labeled legacy and do not imply a report.

## Settlement and failure behavior

1. The authenticated user selects categories and requests an estimate.
2. `POST /assessments` atomically stores a job and **holds** the calculated cost. Available balance falls by the hold; total balance has not yet been debited.
3. The service processes evidence and builds a report. For a completed job, it stores the report and PDF and commits the token charge in one database transaction.
4. On processing failure or cancellation, the hold is released with no final charge. An insufficient available balance prevents the job from starting.
5. Stable idempotency keys tie retries to the same logical request. Database transactions and uniqueness constraints prevent double reservation or double debit under concurrent requests.

Only the trusted backend can settle ordinary `/tokens/commit` and `/tokens/release` operations. The browser never receives `SERVICE_API_KEY`. Assessment-linked reservations cannot be settled separately from their assessment workflow. The optional old `/demo/*` simulator is disabled in the normal startup and remains distinct from report-producing operations.

## Business assumptions still to measure

Token bundle prices and subscriptions would require observed hosting cost, assessment duration, support work, taxes and payment integration. The fixed demonstration charge is per selected assessment, not per HTTP probe or per finding. Failed work is not charged. A completed report remains accessible without charging again. These are design choices for a university project, not promises about a production security service.

The reusable backend can be handed to the teammate independently of the demonstration UI. [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md) describes how to use the team's identity and one authoritative balance store.

