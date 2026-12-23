"""Reusable FastAPI token API and optional, isolated billing demonstration."""

from contextlib import asynccontextmanager, closing
import sqlite3

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .assessments import (
    AssessmentError, AssessmentProcessor, cancel_assessment, create_assessment,
    evidence_catalog, get_assessment, get_pdf, get_report as get_assessment_report,
    get_status, list_assessments,
)
from .config import Settings
from .db import connect, init_db, transaction
from .evidence import EvidenceError
from .ledger import LedgerError, ensure_wallet, get_history, get_wallet, reserve, settle
from .live_assessment import LiveAssessmentError
from .pricing import BASE_COST, CATEGORY_COST, CATEGORIES, calculate_cost
from .reports import get_report, list_reports
from .schemas import (
    AssessmentCreate, AssessmentList, AssessmentReport, AssessmentResponse, AssessmentStatus,
    AuthResponse, CategorySelection, CommitRequest, Credentials, DemoInsufficientRequest,
    DemoSettleRequest, EstimateResponse, HistoryResponse, LoginCredentials,
    PricingResponse, ReleaseRequest, ReportDetail, ReportList, ReservationResponse,
    ReserveRequest, SettlementResponse, WalletResponse,
)
from .security import create_access_token, get_current_user, password_verify, register_user, require_service


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        init_db(application.state.settings.database_path)
        processor = AssessmentProcessor(application.state.settings)
        application.state.assessment_processor = processor
        processor.recover()
        try:
            yield
        finally:
            processor.close()

    app = FastAPI(
        title="Sentinel AI Security Assessment Platform API",
        version="2.0.0",
        description=(
            "Assessment reports from selected completed research evidence or bounded live tests "
            "against an isolated local DVWA lab. Atomic token reservation and settlement."
        ),
        lifespan=lifespan,
        openapi_tags=[
            {"name": "Authentication", "description": "Local demo accounts. Replace the principal dependency when integrating."},
            {"name": "Tokens", "description": "Customer pricing, wallet, reservation, and history."},
            {"name": "Settlement", "description": "Service-key-only final debit or release."},
            {"name": "Billing demo", "description": "Optional billing-only scenarios; no assessment agents are launched."},
            {"name": "Assessments", "description": "Persistent assessments, processing status, saved reports and PDF."},
            {"name": "Research analytics", "description": "Read-only aggregate historical policy comparisons."},
        ],
    )
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Service-Key"],
    )

    @app.exception_handler(LedgerError)
    async def ledger_error_handler(_request: Request, error: LedgerError):
        return JSONResponse(status_code=error.status_code, content={"error": {"code": error.code, "message": error.message}})

    @app.exception_handler(AssessmentError)
    @app.exception_handler(EvidenceError)
    @app.exception_handler(LiveAssessmentError)
    async def assessment_error_handler(_request: Request, error):
        return JSONResponse(status_code=error.status_code, content={"error": {"code": error.code, "message": error.message}})

    @app.get("/health", tags=["Tokens"], summary="Health check")
    def health():
        return {"status": "ok"}

    @app.post("/auth/register", response_model=AuthResponse, status_code=201, tags=["Authentication"], summary="Register a local demo account")
    def register(body: Credentials, request: Request):
        email = str(body.email).lower()
        try:
            with transaction(request.app.state.settings.database_path) as connection:
                user_id = register_user(connection, email, body.password)
                ensure_wallet(connection, user_id)
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Email already registered") from None
        return {"access_token": create_access_token(user_id, request.app.state.settings.jwt_secret), "token_type": "bearer"}

    @app.post("/auth/login", response_model=AuthResponse, tags=["Authentication"], summary="Log in to a local demo account")
    def login(body: LoginCredentials, request: Request):
        with closing(connect(request.app.state.settings.database_path)) as connection:
            user = connection.execute("SELECT id,password_hash FROM users WHERE email = ? AND auth_source = 'demo'", (str(body.email).lower(),)).fetchone()
        if user is None or user["password_hash"] is None or not password_verify(body.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        return {"access_token": create_access_token(user["id"], request.app.state.settings.jwt_secret), "token_type": "bearer"}

    @app.get("/tokens/me", response_model=WalletResponse, tags=["Tokens"], summary="Get authenticated user's token wallet")
    def my_wallet(request: Request, user_id: str = Depends(get_current_user)):
        return get_wallet(request.app.state.settings.database_path, user_id)

    @app.get("/tokens/pricing", response_model=PricingResponse, tags=["Tokens"], summary="Get authoritative token prices")
    def pricing():
        return {"base_cost": BASE_COST, "category_cost": CATEGORY_COST, "categories": [vars(category) for category in CATEGORIES]}

    @app.post("/tokens/estimate", response_model=EstimateResponse, tags=["Tokens"], summary="Estimate a category selection")
    def estimate(body: CategorySelection):
        return {"categories": body.categories, "base_cost": BASE_COST, "category_cost": CATEGORY_COST, "cost": calculate_cost(body.categories)}

    @app.post("/tokens/reserve", response_model=ReservationResponse, tags=["Tokens"], summary="Reserve available tokens atomically")
    def reserve_tokens(body: ReserveRequest, request: Request, user_id: str = Depends(get_current_user)):
        return reserve(
            request.app.state.settings.database_path, user_id, body.categories,
            body.idempotency_key, reservation_minutes=request.app.state.settings.reservation_minutes,
        )

    @app.post("/tokens/commit", response_model=SettlementResponse, tags=["Settlement"], summary="Commit a reservation after a successful assessment")
    def commit_tokens(body: CommitRequest, request: Request, _service: None = Depends(require_service)):
        return settle(request.app.state.settings.database_path, body.reservation_id, body.idempotency_key, "commit", report_id=body.report_id)

    @app.post("/tokens/release", response_model=SettlementResponse, tags=["Settlement"], summary="Release a reservation after failure or cancellation")
    def release_tokens(body: ReleaseRequest, request: Request, _service: None = Depends(require_service)):
        return settle(request.app.state.settings.database_path, body.reservation_id, body.idempotency_key, "release")

    @app.get("/tokens/history", response_model=HistoryResponse, tags=["Tokens"], summary="Get authenticated user's transaction history")
    def history(request: Request, limit: int = Query(default=100, ge=1, le=200), offset: int = Query(default=0, ge=0), user_id: str = Depends(get_current_user)):
        return get_history(request.app.state.settings.database_path, user_id, limit=limit, offset=offset)

    @app.get("/assessments/evidence", tags=["Assessments"], summary="Get research evidence and local live-lab availability")
    def assessment_evidence(request: Request, _user_id: str = Depends(get_current_user)):
        return evidence_catalog(request.app.state.settings)

    @app.post("/assessments", response_model=AssessmentResponse, status_code=202, tags=["Assessments"], summary="Start an assessment report analysis")
    def start_assessment(body: AssessmentCreate, request: Request, user_id: str = Depends(get_current_user)):
        assessment, _created = create_assessment(
            request.app.state.settings, user_id, body.categories, body.mode, body.idempotency_key,
        )
        if assessment["status"] in {"PENDING", "PROCESSING"}:
            request.app.state.assessment_processor.enqueue(assessment["id"])
        return assessment

    @app.get("/assessments", response_model=AssessmentList, tags=["Assessments"], summary="List the current user's assessments")
    def assessments(request: Request, limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0), user_id: str = Depends(get_current_user)):
        return list_assessments(request.app.state.settings.database_path, user_id, limit=limit, offset=offset)

    @app.get("/assessments/{assessment_id}/status", response_model=AssessmentStatus, tags=["Assessments"], summary="Get persisted processing stage events")
    def assessment_status(assessment_id: str, request: Request, user_id: str = Depends(get_current_user)):
        return get_status(request.app.state.settings.database_path, assessment_id, user_id)

    @app.get("/assessments/{assessment_id}/report", response_model=AssessmentReport, tags=["Assessments"], summary="Get saved assessment report snapshot")
    def assessment_report(assessment_id: str, request: Request, user_id: str = Depends(get_current_user)):
        return get_assessment_report(request.app.state.settings.database_path, assessment_id, user_id)

    @app.get("/assessments/{assessment_id}/report/pdf", tags=["Assessments"], summary="Download the saved assessment PDF")
    def assessment_pdf(assessment_id: str, request: Request, user_id: str = Depends(get_current_user)):
        document = get_pdf(request.app.state.settings.database_path, assessment_id, user_id)
        return Response(document, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="sentinel-{assessment_id}.pdf"'})

    @app.post("/assessments/{assessment_id}/cancel", response_model=AssessmentResponse, tags=["Assessments"], summary="Cancel a pending assessment and release its hold")
    def cancel(assessment_id: str, request: Request, user_id: str = Depends(get_current_user)):
        return cancel_assessment(request.app.state.settings.database_path, assessment_id, user_id)

    @app.get("/assessments/{assessment_id}", response_model=AssessmentResponse, tags=["Assessments"], summary="Get one owned assessment")
    def assessment(assessment_id: str, request: Request, user_id: str = Depends(get_current_user)):
        return get_assessment(request.app.state.settings.database_path, assessment_id, user_id)

    def demo_enabled(request: Request) -> None:
        if not request.app.state.settings.demo_mode:
            raise HTTPException(status_code=404, detail="Billing demo is disabled")

    @app.post("/demo/settle", response_model=SettlementResponse, tags=["Billing demo"], summary="Simulate a billing-only success or failure")
    def demo_settle(body: DemoSettleRequest, request: Request, user_id: str = Depends(get_current_user), _demo: None = Depends(demo_enabled)):
        operation = "commit" if body.outcome == "success" else "release"
        return settle(
            request.app.state.settings.database_path, body.reservation_id,
            body.idempotency_key, operation, expected_user_id=user_id,
            expected_wallet_kind="main",
        )

    @app.post("/demo/insufficient", tags=["Billing demo"], summary="Exercise real insufficient-balance handling on a zero-balance sandbox wallet")
    def demo_insufficient(body: DemoInsufficientRequest, request: Request, user_id: str = Depends(get_current_user), _demo: None = Depends(demo_enabled)):
        path = request.app.state.settings.database_path
        with transaction(path) as connection:
            ensure_wallet(connection, user_id, kind="insufficient_demo", initial_balance=0)
        return reserve(path, user_id, ["sqli"], body.idempotency_key, kind="insufficient_demo")

    @app.get("/reports", response_model=ReportList, tags=["Research analytics"], summary="List historical policy comparison reports")
    def reports(request: Request, _user_id: str = Depends(get_current_user)):
        return list_reports(request.app.state.settings.research_results_dir)

    @app.get("/reports/{report_id}", response_model=ReportDetail, tags=["Research analytics"], summary="Read one historical policy comparison report")
    def report(report_id: str, request: Request, _user_id: str = Depends(get_current_user)):
        item = get_report(request.app.state.settings.research_results_dir, report_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Report not found")
        return item

    return app


app = create_app()

