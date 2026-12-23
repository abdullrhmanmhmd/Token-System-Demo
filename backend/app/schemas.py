"""Public request validation and OpenAPI shapes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .pricing import CATEGORY_IDS


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(StrictModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginCredentials(StrictModel):
    email: EmailStr
    password: str = Field(max_length=128)


class CategorySelection(StrictModel):
    categories: list[str] = Field(default_factory=list, max_length=len(CATEGORY_IDS))

    @field_validator("categories")
    @classmethod
    def validate_categories(cls, categories: list[str]) -> list[str]:
        if len(categories) != len(set(categories)):
            raise ValueError("Duplicate category selections are not allowed")
        unknown = set(categories) - CATEGORY_IDS
        if unknown:
            raise ValueError("Unknown category: " + ", ".join(sorted(unknown)))
        return sorted(categories)


class ReserveRequest(CategorySelection):
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")


class AssessmentCreate(CategorySelection):
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    mode: Literal["research", "live"] = "research"

    @field_validator("categories")
    @classmethod
    def require_selection(cls, categories: list[str]) -> list[str]:
        if not categories:
            raise ValueError("Select at least one assessment category")
        return categories


class CommitRequest(StrictModel):
    reservation_id: str
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    report_id: str | None = Field(default=None, max_length=128)


class ReleaseRequest(StrictModel):
    reservation_id: str
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")


class DemoSettleRequest(ReleaseRequest):
    outcome: Literal["success", "failure"]


class DemoInsufficientRequest(StrictModel):
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")


class AuthResponse(StrictModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class WalletResponse(StrictModel):
    user_id: str
    balance: int
    reserved: int
    available: int
    total_spent: int
    completed_transactions: int
    released_reservations: int


class CategoryResponse(StrictModel):
    id: str
    label: str
    description: str


class PricingResponse(StrictModel):
    base_cost: int
    category_cost: int
    categories: list[CategoryResponse]


class EstimateResponse(StrictModel):
    categories: list[str]
    base_cost: int
    category_cost: int
    cost: int


class ReservationResponse(StrictModel):
    reservation_id: str
    status: Literal["reserved", "committed", "released", "expired"]
    cost: int
    categories: list[str]
    created_at: str
    expires_at: str


class SettlementResponse(StrictModel):
    reservation_id: str
    status: Literal["committed", "released"]
    cost: int
    report_id: str | None


class TransactionResponse(StrictModel):
    id: str
    type: str
    amount: int
    reserved_delta: int
    balance_after: int
    available_after: int
    reservation_id: str | None
    report_id: str | None
    assessment_id: str | None
    categories: list[str]
    legacy_billing_demo: bool
    created_at: str


class HistoryResponse(StrictModel):
    items: list[TransactionResponse]
    total: int
    next_offset: int | None


class MetricResponse(StrictModel):
    name: str
    requests: int
    success_evidence: int
    blocked: int
    errors: int


class ReportSummary(StrictModel):
    id: str
    title: str
    created_at: str
    label: str
    mode: str
    security: str
    summary: str
    metrics: list[MetricResponse]


class ReportDetail(ReportSummary):
    notes: list[str]


class ReportList(StrictModel):
    items: list[ReportSummary]


class AssessmentResponse(StrictModel):
    id: str
    user_id: str
    categories: list[str]
    mode: Literal["research", "live"]
    environment: str
    evidence_source: str | None
    original_experiment_at: str | None
    started_at: str | None
    completed_at: str | None
    processing_duration_ms: int | None
    token_cost: int
    reservation_id: str
    status: Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED", "CANCELLED"]
    stage: str
    report_id: str | None
    error_detail: str | None
    created_at: str


class AssessmentEvent(StrictModel):
    stage: str
    at: str
    detail: str | None = None


class AssessmentStatus(AssessmentResponse):
    events: list[AssessmentEvent]


class AssessmentList(StrictModel):
    items: list[AssessmentResponse]
    total: int
    next_offset: int | None


class ReportEvidence(StrictModel):
    kind: Literal["historical_research", "live_dvwa"]
    source_file: str | None
    source_sha256: str | None
    experiment_at: str | None
    target_label: str | None
    security_level: str | None


class ReportMetrics(StrictModel):
    total_test_cases: int
    blocked: int
    unblocked: int | None
    verified_observations: int
    inconclusive: int | None
    errors: int
    protection_coverage_percent: float | None


class CategoryBreakdown(StrictModel):
    id: str
    label: str
    requests: int
    blocked: int
    unblocked: int | None
    success_evidence: int
    inconclusive: int | None
    errors: int
    coverage_percent: float | None


class ReportRisk(StrictModel):
    severity: str
    score: float | None
    explanation: str


class ReportFinding(StrictModel):
    category: str
    title: str
    evidence_type: str
    verified_observations: int
    summary: str


class AssessmentReport(StrictModel):
    id: str
    assessment_id: str
    title: str
    mode: Literal["research", "live"]
    environment: str
    selected_categories: list[str]
    evidence: ReportEvidence
    generated_at: str
    processing_duration_ms: int
    tokens_spent: int
    executive_summary: str
    metrics: ReportMetrics
    category_breakdown: list[CategoryBreakdown]
    findings: list[ReportFinding]
    risk: ReportRisk
    recommendations: list[str]
    notes: list[str]

