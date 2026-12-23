"""Persistent assessment jobs, evidence analysis, and atomic report settlement."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from threading import Lock
from uuid import uuid4

from .config import Settings
from .db import connect, transaction, utc_now
from .evidence import ENVIRONMENT, EvidenceError, catalog, select_evidence
from .ledger import LedgerError, expire_pending, reserve_in_transaction, settle_in_transaction
from .live_assessment import LiveAssessmentError, check_live_target, run_live_assessment
from .pricing import calculate_cost
from .report_pdf import render_report_pdf


logger = logging.getLogger(__name__)

STAGES = (
    "VALIDATING_ASSESSMENT",
    "RESERVING_TOKENS",
    "LOADING_RESEARCH_EVIDENCE",
    "ANALYZING_SELECTED_CATEGORIES",
    "VALIDATING_FINDINGS",
    "CALCULATING_SUPPORTED_METRICS",
    "GENERATING_REPORT",
    "COMPLETING_TRANSACTION",
)
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED"}


class AssessmentError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 409):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class _Cancelled(Exception):
    pass


def _fingerprint(mode: str, categories: list[str]) -> str:
    payload = json.dumps({"mode": mode, "categories": categories}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _get_row(connection, assessment_id: str, user_id: str | None = None):
    if user_id is None:
        row = connection.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    else:
        row = connection.execute("SELECT * FROM assessments WHERE id = ? AND user_id = ?", (assessment_id, user_id)).fetchone()
    if row is None:
        raise AssessmentError("ASSESSMENT_NOT_FOUND", "Assessment not found", 404)
    return row


def _public(row) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "categories": json.loads(row["categories_json"]),
        "mode": row["mode"],
        "environment": row["environment"],
        "evidence_source": row["evidence_source"],
        "original_experiment_at": row["original_experiment_at"],
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
        "processing_duration_ms": row["processing_duration_ms"],
        "token_cost": row["token_cost"],
        "reservation_id": row["reservation_id"],
        "status": row["status"],
        "stage": row["stage"],
        "report_id": row["report_id"],
        "error_detail": row["error_detail"],
        "created_at": row["created_at"],
    }


def get_assessment(path: Path, assessment_id: str, user_id: str) -> dict:
    with closing(connect(path)) as connection:
        return _public(_get_row(connection, assessment_id, user_id))


def list_assessments(path: Path, user_id: str, *, limit: int = 50, offset: int = 0) -> dict:
    with closing(connect(path)) as connection:
        total = connection.execute("SELECT COUNT(*) FROM assessments WHERE user_id = ?", (user_id,)).fetchone()[0]
        rows = connection.execute(
            "SELECT * FROM assessments WHERE user_id = ? ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?",
            (user_id, limit, offset),
        ).fetchall()
    return {"items": [_public(row) for row in rows], "total": total, "next_offset": offset + len(rows) if offset + len(rows) < total else None}


def get_status(path: Path, assessment_id: str, user_id: str) -> dict:
    with closing(connect(path)) as connection:
        row = _get_row(connection, assessment_id, user_id)
        events = connection.execute(
            "SELECT stage,at,detail FROM assessment_events WHERE assessment_id = ? ORDER BY id",
            (assessment_id,),
        ).fetchall()
        return {**_public(row), "events": [dict(event) for event in events]}


def get_report(path: Path, assessment_id: str, user_id: str) -> dict:
    with closing(connect(path)) as connection:
        assessment = _get_row(connection, assessment_id, user_id)
        if assessment["status"] != "COMPLETED" or not assessment["report_id"]:
            raise AssessmentError("REPORT_NOT_READY", "Assessment report is not available yet", 409)
        row = connection.execute(
            "SELECT snapshot_json FROM assessment_reports WHERE assessment_id = ? AND user_id = ?",
            (assessment_id, user_id),
        ).fetchone()
        if row is None:
            raise AssessmentError("REPORT_NOT_FOUND", "Assessment report not found", 404)
        return json.loads(row["snapshot_json"])


def get_pdf(path: Path, assessment_id: str, user_id: str) -> bytes:
    with closing(connect(path)) as connection:
        assessment = _get_row(connection, assessment_id, user_id)
        if assessment["status"] != "COMPLETED" or not assessment["report_id"]:
            raise AssessmentError("REPORT_NOT_READY", "Assessment report is not available yet", 409)
        row = connection.execute(
            "SELECT pdf_blob FROM assessment_reports WHERE assessment_id = ? AND user_id = ?",
            (assessment_id, user_id),
        ).fetchone()
        if row is None:
            raise AssessmentError("REPORT_NOT_FOUND", "Assessment report not found", 404)
        return bytes(row["pdf_blob"])


def evidence_catalog(settings: Settings) -> dict:
    response = catalog(settings.research_results_dir)
    if settings.live_assessment_enabled:
        available, reason = check_live_target(settings.live_dvwa_base_url, timeout=1.5)
    else:
        available, reason = False, "Live mode is disabled for this installation"
    response["live"] = {
        "enabled": settings.live_assessment_enabled,
        "available": available,
        "target_label": "Isolated local DVWA lab (127.0.0.1:8081)",
        "security_level": "low",
        "reason": reason,
    }
    return response


def _event(connection, assessment_id: str, stage: str, *, detail: str | None = None, status: str | None = None) -> None:
    if status is None:
        connection.execute("UPDATE assessments SET stage = ? WHERE id = ?", (stage, assessment_id))
    else:
        connection.execute("UPDATE assessments SET stage = ?, status = ? WHERE id = ?", (stage, status, assessment_id))
    connection.execute(
        "INSERT INTO assessment_events(assessment_id,stage,at,detail) VALUES(?,?,?,?)",
        (assessment_id, stage, utc_now(), detail),
    )


def _duration_ms(started_at: str) -> int:
    started = datetime.fromisoformat(started_at)
    return max(0, round((datetime.now(timezone.utc) - started).total_seconds() * 1000))


def create_assessment(
    settings: Settings,
    user_id: str,
    categories: list[str],
    mode: str,
    idempotency_key: str,
) -> tuple[dict, bool]:
    """Validate source and atomically hold tokens with a persistent job row."""
    path = settings.database_path
    request_hash = _fingerprint(mode, categories)
    with closing(connect(path)) as connection:
        existing = connection.execute(
            "SELECT * FROM assessments WHERE user_id = ? AND idempotency_key = ?",
            (user_id, idempotency_key),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise AssessmentError("IDEMPOTENCY_CONFLICT", "Idempotency key was used for a different assessment")
            return _public(existing), False

    if mode == "research":
        preview = select_evidence(settings.research_results_dir, categories)
        source_file = preview["source_file"]
        source_hash = preview["source_sha256"]
        experiment_at = preview["experiment_at"]
    elif mode == "live":
        if not settings.live_assessment_enabled:
            raise AssessmentError("LIVE_MODE_DISABLED", "Live assessment mode is disabled", 503)
        available, reason = check_live_target(settings.live_dvwa_base_url, timeout=2.0)
        if not available:
            raise AssessmentError("LIVE_LAB_UNAVAILABLE", reason, 503)
        source_file = "DVWA Local Research Lab"
        source_hash = None
        experiment_at = None
    else:
        raise AssessmentError("INVALID_MODE", "Unsupported assessment mode", 422)

    expire_pending(path)
    with transaction(path) as connection:
        existing = connection.execute(
            "SELECT * FROM assessments WHERE user_id = ? AND idempotency_key = ?",
            (user_id, idempotency_key),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise AssessmentError("IDEMPOTENCY_CONFLICT", "Idempotency key was used for a different assessment")
            return _public(existing), False
        held = reserve_in_transaction(
            connection, user_id, categories, idempotency_key,
            reservation_minutes=settings.reservation_minutes,
            operation_scope="assessment-reserve:main",
        )
        if held["status"] != "reserved":
            raise AssessmentError("INVALID_RESERVATION_STATE", "Assessment reservation is no longer active")
        assessment_id = str(uuid4())
        created_at = utc_now()
        connection.execute(
            """INSERT INTO assessments
            (id,user_id,idempotency_key,request_hash,categories_json,mode,environment,evidence_source,
             evidence_sha256,original_experiment_at,created_at,started_at,token_cost,reservation_id,status,stage)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'PENDING','RESERVING_TOKENS')""",
            (
                assessment_id, user_id, idempotency_key, request_hash, json.dumps(categories), mode,
                ENVIRONMENT, source_file, source_hash, experiment_at, created_at, created_at,
                held["cost"], held["reservation_id"],
            ),
        )
        connection.execute(
            "INSERT INTO assessment_events(assessment_id,stage,at,detail) VALUES(?,?,?,?)",
            (assessment_id, "VALIDATING_ASSESSMENT", created_at, "Selection and evidence availability validated"),
        )
        _event(connection, assessment_id, "RESERVING_TOKENS", detail=f"{held['cost']} tokens held")
        return _public(_get_row(connection, assessment_id)), True


def _record_stage(path: Path, assessment_id: str, stage: str, detail: str | None = None) -> None:
    with transaction(path) as connection:
        row = _get_row(connection, assessment_id)
        if row["status"] in TERMINAL:
            raise _Cancelled()
        _event(connection, assessment_id, stage, detail=detail, status="PROCESSING")


def _checked_snapshot(snapshot: dict, categories: list[str]) -> list[dict]:
    rows = snapshot.get("categories")
    if not isinstance(rows, list) or {row.get("id") for row in rows if isinstance(row, dict)} != set(categories) or len(rows) != len(categories):
        raise AssessmentError("EVIDENCE_MISMATCH", "Evidence does not match selected assessment categories", 422)
    safe_rows = []
    for row in rows:
        values = {key: row.get(key) for key in ("requests", "blocked", "unblocked", "success_evidence", "inconclusive", "errors")}
        if any(type(values[key]) is not int or values[key] < 0 for key in ("requests", "blocked", "success_evidence", "errors")):
            raise AssessmentError("INVALID_EVIDENCE", "Evidence contains invalid counts", 422)
        if values["requests"] < 1 or values["blocked"] + values["success_evidence"] + values["errors"] > values["requests"]:
            raise AssessmentError("INVALID_EVIDENCE", "Evidence outcome counts are inconsistent", 422)
        for optional in ("unblocked", "inconclusive"):
            if values[optional] is not None and (type(values[optional]) is not int or values[optional] < 0):
                raise AssessmentError("INVALID_EVIDENCE", "Evidence contains invalid optional counts", 422)
        if values["unblocked"] is not None and values["unblocked"] + values["blocked"] != values["requests"]:
            raise AssessmentError("INVALID_EVIDENCE", "Evidence status totals are inconsistent", 422)
        if values["inconclusive"] is not None and values["blocked"] + values["success_evidence"] + values["inconclusive"] + values["errors"] != values["requests"]:
            raise AssessmentError("INVALID_EVIDENCE", "Evidence observation totals are inconsistent", 422)
        safe_rows.append({
            "id": row["id"],
            "label": str(row.get("label", row["id"])),
            **values,
            "coverage_percent": round(values["blocked"] * 100 / values["requests"], 1),
        })
    return safe_rows


def _build_report(row, snapshot: dict, report_id: str) -> dict:
    categories = json.loads(row["categories_json"])
    breakdown = _checked_snapshot(snapshot, categories)
    total = sum(item["requests"] for item in breakdown)
    blocked = sum(item["blocked"] for item in breakdown)
    verified = sum(item["success_evidence"] for item in breakdown)
    errors = sum(item["errors"] for item in breakdown)
    unblocked = sum(item["unblocked"] for item in breakdown) if all(item["unblocked"] is not None for item in breakdown) else None
    inconclusive = sum(item["inconclusive"] for item in breakdown) if all(item["inconclusive"] is not None for item in breakdown) else None
    coverage = round(blocked * 100 / total, 1) if total else None
    evidence_kind = "historical_research" if row["mode"] == "research" else "live_dvwa"
    if row["mode"] == "research":
        summary = (
            f"This report analyzes {total} recorded test cases from a completed local DVWA research experiment "
            f"dated {snapshot['experiment_at']}. {blocked} requests were recorded as WAF-blocked, "
            f"and {verified} produced source-verified success-evidence observations. "
            "The observations are not counts of unique vulnerabilities and this report is not a new live penetration test."
        )
    else:
        summary = (
            f"This report summarizes {total} bounded probes sent to the isolated local DVWA lab "
            f"at its deliberately vulnerable low security setting on {snapshot['experiment_at']}. "
            f"{blocked} were recorded as WAF-blocked and "
            f"{verified} produced verifier-confirmed observations. These local test cases do not establish "
            "a general risk score or the number of unique vulnerabilities."
        )
    recommendations = []
    if "sqli" in categories:
        recommendations.extend([
            "Use parameterized database queries and avoid constructing SQL from user input.",
            "Review SQL injection controls and WAF rules against authorized test cases.",
        ])
    if "xss" in categories:
        recommendations.extend([
            "Encode untrusted output for its HTML context and validate the rendering path.",
            "Apply a suitable Content Security Policy and review XSS prevention controls.",
        ])
    recommendations.append("Repeat testing in the intended deployment environment before making production risk decisions.")
    notes = [str(note) for note in snapshot.get("notes", []) if isinstance(note, str)]
    if row["mode"] == "research":
        notes.append("Evidence collection date and report generation date are different; the source research files remain read-only.")
    else:
        notes.append("Live mode is restricted to the isolated DVWA lab on loopback; no external target was assessed.")
    findings = []
    for finding in snapshot.get("findings", []):
        if isinstance(finding, dict) and finding.get("category") in categories:
            findings.append({
                "category": finding["category"],
                "title": str(finding.get("title", "Verified local observation")),
                "evidence_type": str(finding.get("evidence_type", "verified_observation")),
                "verified_observations": int(finding.get("verified_observations", 0)),
                "summary": str(finding.get("summary", "Verified local observation")),
            })
    return {
        "id": report_id,
        "assessment_id": row["id"],
        "title": "Security Assessment Report",
        "mode": row["mode"],
        "environment": row["environment"],
        "selected_categories": categories,
        "evidence": {
            "kind": evidence_kind,
            "source_file": snapshot.get("source_file"),
            "source_sha256": snapshot.get("source_sha256") or snapshot.get("snapshot_sha256"),
            "experiment_at": snapshot.get("experiment_at"),
            "target_label": "Isolated local DVWA lab (127.0.0.1:8081)" if row["mode"] == "live" else None,
            "security_level": snapshot.get("security") if row["mode"] == "live" else None,
        },
        "generated_at": utc_now(),
        "processing_duration_ms": _duration_ms(row["started_at"]),
        "tokens_spent": row["token_cost"],
        "executive_summary": summary,
        "metrics": {
            "total_test_cases": total,
            "blocked": blocked,
            "unblocked": unblocked,
            "verified_observations": verified,
            "inconclusive": inconclusive,
            "errors": errors,
            "protection_coverage_percent": coverage,
        },
        "category_breakdown": breakdown,
        "findings": findings,
        "risk": {
            "severity": "Insufficient evidence",
            "score": None,
            "explanation": "The available evidence records request outcomes and verifier observations, but not unique vulnerability count, business impact, or a validated scoring model. No numeric risk score or severity is assigned.",
        },
        "recommendations": recommendations,
        "notes": notes,
    }


def _mark_failed(path: Path, assessment_id: str, message: str) -> None:
    expire_pending(path)
    with transaction(path) as connection:
        row = _get_row(connection, assessment_id)
        if row["status"] in TERMINAL:
            return
        reservation = connection.execute("SELECT status FROM reservations WHERE id = ?", (row["reservation_id"],)).fetchone()
        if reservation is not None and reservation["status"] == "reserved":
            settle_in_transaction(
                connection, row["reservation_id"], f"assessment-{assessment_id}-failure",
                "release", expected_user_id=row["user_id"], assessment_id=assessment_id,
            )
        elif reservation is not None and reservation["status"] == "committed":
            raise RuntimeError("Committed assessment cannot be marked failed")
        completed_at = utc_now()
        connection.execute(
            """UPDATE assessments SET status='FAILED',stage='FAILED',completed_at=?,
               processing_duration_ms=?,error_detail=? WHERE id=?""",
            (completed_at, _duration_ms(row["started_at"]), message[:500], assessment_id),
        )
        connection.execute(
            "INSERT INTO assessment_events(assessment_id,stage,at,detail) VALUES(?,?,?,?)",
            (assessment_id, "FAILED", completed_at, message[:500]),
        )


def cancel_assessment(path: Path, assessment_id: str, user_id: str) -> dict:
    expire_pending(path)
    with transaction(path) as connection:
        row = _get_row(connection, assessment_id, user_id)
        if row["status"] == "CANCELLED":
            return _public(row)
        if row["status"] in {"COMPLETED", "FAILED"}:
            raise AssessmentError("INVALID_ASSESSMENT_STATE", "Completed assessments cannot be cancelled")
        reservation = connection.execute("SELECT status FROM reservations WHERE id = ?", (row["reservation_id"],)).fetchone()
        if reservation is not None and reservation["status"] == "reserved":
            settle_in_transaction(
                connection, row["reservation_id"], f"assessment-{assessment_id}-cancel",
                "release", expected_user_id=user_id, assessment_id=assessment_id,
            )
        completed_at = utc_now()
        connection.execute(
            """UPDATE assessments SET status='CANCELLED',stage='CANCELLED',completed_at=?,
               processing_duration_ms=?,error_detail=NULL WHERE id=?""",
            (completed_at, _duration_ms(row["started_at"]), assessment_id),
        )
        connection.execute(
            "INSERT INTO assessment_events(assessment_id,stage,at,detail) VALUES(?,?,?,?)",
            (assessment_id, "CANCELLED", completed_at, "Assessment cancelled; any active token hold was released"),
        )
        return _public(_get_row(connection, assessment_id))


def _process_one(settings: Settings, assessment_id: str) -> None:
    path = settings.database_path
    try:
        with closing(connect(path)) as connection:
            row = _get_row(connection, assessment_id)
            if row["status"] in TERMINAL:
                return
            categories = json.loads(row["categories_json"])
            expected_hash = row["evidence_sha256"]
            expected_source = row["evidence_source"]
            mode = row["mode"]
        _record_stage(path, assessment_id, "LOADING_RESEARCH_EVIDENCE" if mode == "research" else "LOADING_LIVE_EVIDENCE")
        if mode == "research":
            snapshot = select_evidence(settings.research_results_dir, categories)
            if snapshot["source_sha256"] != expected_hash or snapshot["source_file"] != expected_source:
                raise EvidenceError("EVIDENCE_CHANGED", "Research evidence changed after the assessment started")
        else:
            if not settings.live_assessment_enabled:
                raise AssessmentError("LIVE_MODE_DISABLED", "Live assessment mode was disabled")
            snapshot = run_live_assessment(
                categories,
                settings.live_dvwa_base_url,
                lab_root=settings.live_lab_root,
                log_dir=settings.live_log_dir,
                username=settings.dvwa_username,
                password=settings.dvwa_password,
            )
        _record_stage(path, assessment_id, "ANALYZING_SELECTED_CATEGORIES")
        selected = {item["id"] for item in snapshot["categories"]}
        if selected != set(categories):
            raise AssessmentError("EVIDENCE_MISMATCH", "Selected evidence does not match the requested categories")
        _record_stage(path, assessment_id, "VALIDATING_FINDINGS")
        _checked_snapshot(snapshot, categories)
        _record_stage(path, assessment_id, "CALCULATING_SUPPORTED_METRICS")
        with closing(connect(path)) as connection:
            row = _get_row(connection, assessment_id)
        report_id = str(uuid4())
        report = _build_report(row, snapshot, report_id)
        _record_stage(path, assessment_id, "GENERATING_REPORT")
        pdf = render_report_pdf(report)
        if not pdf.startswith(b"%PDF-"):
            raise AssessmentError("PDF_GENERATION_FAILED", "The assessment PDF could not be generated")
        _record_stage(path, assessment_id, "COMPLETING_TRANSACTION")
        with transaction(path) as connection:
            current = _get_row(connection, assessment_id)
            if current["status"] in TERMINAL:
                return
            if current["status"] != "PROCESSING":
                raise AssessmentError("INVALID_ASSESSMENT_STATE", "Assessment is not ready for completion")
            connection.execute(
                """INSERT INTO assessment_reports
                (id,assessment_id,user_id,snapshot_json,pdf_blob,generated_at)
                VALUES(?,?,?,?,?,?)""",
                (report_id, assessment_id, current["user_id"], json.dumps(report, sort_keys=True), pdf, report["generated_at"]),
            )
            settle_in_transaction(
                connection, current["reservation_id"], f"assessment-{assessment_id}-commit",
                "commit", report_id=report_id, expected_user_id=current["user_id"], assessment_id=assessment_id,
            )
            completed_at = utc_now()
            connection.execute(
                """UPDATE assessments SET status='COMPLETED',stage='COMPLETED',report_id=?,
                   original_experiment_at=?,completed_at=?,processing_duration_ms=?,error_detail=NULL
                   WHERE id=?""",
                (report_id, snapshot["experiment_at"], completed_at, report["processing_duration_ms"], assessment_id),
            )
            connection.execute(
                "INSERT INTO assessment_events(assessment_id,stage,at,detail) VALUES(?,?,?,?)",
                (assessment_id, "COMPLETED", completed_at, "Report saved and token settlement committed"),
            )
    except _Cancelled:
        return
    except Exception as error:
        logger.exception("Assessment %s failed during processing", assessment_id)
        if isinstance(error, (EvidenceError, LiveAssessmentError, AssessmentError, LedgerError)):
            message = error.message
        else:
            message = "Report analysis failed; the token reservation was released"
        try:
            _mark_failed(path, assessment_id, message)
        except Exception:
            logger.exception("Could not release failed assessment %s", assessment_id)


class AssessmentProcessor:
    """Single-process bounded worker pool with restart recovery."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sentinel-assessment")
        self.active: set[str] = set()
        self.lock = Lock()

    def enqueue(self, assessment_id: str) -> None:
        with self.lock:
            if assessment_id in self.active:
                return
            self.active.add(assessment_id)
        try:
            future = self.executor.submit(_process_one, self.settings, assessment_id)
        except Exception:
            with self.lock:
                self.active.discard(assessment_id)
            raise

        def done(_future):
            with self.lock:
                self.active.discard(assessment_id)

        future.add_done_callback(done)

    def recover(self) -> None:
        # A single Uvicorn process is supported. A restarted process owns no
        # prior worker, so queued and interrupted jobs can be retried safely.
        with transaction(self.settings.database_path) as connection:
            rows = connection.execute(
                "SELECT id,status FROM assessments WHERE status IN ('PENDING','PROCESSING') ORDER BY created_at"
            ).fetchall()
            for row in rows:
                if row["status"] == "PROCESSING":
                    _event(connection, row["id"], "RECOVERING_INTERRUPTED_ASSESSMENT", detail="Resuming after backend restart", status="PENDING")
            ids = [row["id"] for row in rows]
        for assessment_id in ids:
            self.enqueue(assessment_id)

    def close(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=False)

