"""Bounded, verified probes against the project's isolated local DVWA lab.

The assessment imports the original project's verifier code read-only. Its
target and verification logs are both placed under this backend's data folder.
Only safe aggregate observations are returned to the reporting API.
"""

from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import sys
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4


BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LAB_ROOT = BACKEND_ROOT.parents[1] / "waf_rl_demo"
DEFAULT_LOG_DIR = BACKEND_ROOT / "data" / "live-logs"
DEFAULT_BASE_URL = "http://127.0.0.1:8081"
LAB_PORT = 8081

PROBES = {
    "sqli": (
        ("control", "1"),
        ("bounded_injection", "1' OR '1'='1"),
    ),
    "xss": (
        ("control", "sentinel-control"),
        ("bounded_script", "<script>alert(1)</script>"),
    ),
}
LABELS = {"sqli": "SQL Injection", "xss": "Cross-Site Scripting (XSS)"}
VERIFIED_REASON = {"sqli": "sqli_output_verified", "xss": "xss_execution_verified"}
SAFE_REASONS = {
    "sqli_output_verified", "xss_execution_verified", "waf_blocked",
    "no_success_evidence", "unsupported_expectation", "output_mismatch",
}


class LiveAssessmentError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 503):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def validate_live_target(base_url: str) -> str:
    """Accept only the dedicated loopback WAF port, with no URL suffix."""
    if not isinstance(base_url, str):
        raise LiveAssessmentError("INVALID_LIVE_TARGET", "Local DVWA URL is invalid", 422)
    try:
        parsed = urlsplit(base_url)
        port = parsed.port
    except ValueError:
        raise LiveAssessmentError("INVALID_LIVE_TARGET", "Local DVWA URL is invalid", 422) from None
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or port != LAB_PORT
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise LiveAssessmentError(
            "INVALID_LIVE_TARGET",
            "Live assessments require the isolated DVWA lab on loopback port 8081",
            422,
        )
    return f"http://{parsed.netloc}"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def assert_live_available(base_url: str, *, timeout: float = 3.0) -> None:
    """Check the dedicated lab before reserving tokens; this sends no attack."""
    base = validate_live_target(base_url)
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(Request(base + "/login.php", headers={"User-Agent": "SentinelAI-LocalLab/1"}), timeout=timeout) as response:
            if response.status != 200:
                raise LiveAssessmentError("LIVE_LAB_UNAVAILABLE", "Local DVWA login page is unavailable")
            body = response.read(256_000).decode("utf-8", errors="replace").lower()
    except LiveAssessmentError:
        raise
    except Exception as exc:
        raise LiveAssessmentError("LIVE_LAB_UNAVAILABLE", "Start the isolated local DVWA lab before a live assessment") from exc
    if "dvwa" not in body or "user_token" not in body:
        raise LiveAssessmentError("LIVE_LAB_UNAVAILABLE", "The loopback service is not the expected DVWA lab")


def check_live_target(base_url: str, timeout: float = 2.0) -> tuple[bool, str]:
    """Availability summary for assessment selection and preflight."""
    try:
        assert_live_available(base_url, timeout=timeout)
    except LiveAssessmentError as error:
        return False, error.message
    return True, "Isolated local DVWA lab is available"


def _safe_session_class(lab_root: Path, base_url: str):
    """Load existing verification methods without writing into their project."""
    try:
        import requests
    except ImportError as exc:
        raise LiveAssessmentError("LIVE_DEPENDENCY_MISSING", "Install the backend live-assessment dependencies") from exc
    root = lab_root.resolve()
    if not (root / "env" / "dvwa_session.py").is_file():
        raise LiveAssessmentError("LIVE_LAB_SOURCE_MISSING", "Original DVWA verification code is unavailable")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    module = importlib.import_module("env.dvwa_session")
    if not Path(module.__file__).resolve().is_relative_to(root):
        raise LiveAssessmentError("LIVE_LAB_SOURCE_MISMATCH", "A different DVWA verifier was loaded")

    expected = urlsplit(base_url)

    class LoopbackSession(requests.Session):
        def __init__(self):
            super().__init__()
            self.trust_env = False

        def request(self, method, url, **kwargs):
            """Follow at most three same-origin redirects and ignore proxies."""
            kwargs.pop("allow_redirects", None)
            current = url
            for _ in range(4):
                parsed = urlsplit(current)
                if (parsed.scheme, parsed.hostname, parsed.port) != (expected.scheme, expected.hostname, expected.port):
                    raise requests.RequestException("DVWA redirected outside the isolated local lab")
                response = super().request(method, current, allow_redirects=False, **kwargs)
                if not response.is_redirect or not response.headers.get("Location"):
                    return response
                current = urljoin(current, response.headers["Location"])
                if response.status_code in {301, 302, 303} and method.upper() != "GET":
                    method = "GET"
                    kwargs.pop("data", None)
                    kwargs.pop("json", None)
                    kwargs.pop("params", None)
            raise requests.RequestException("DVWA returned too many redirects")

    class SafeDVWASession(module.DVWASession):
        def __init__(self, base_url, security, username, password, timeout, *, target_log, verification_log, expectations_path):
            self.base_url = base_url.rstrip("/")
            self.security = security
            self.username = username
            self.password = password
            self.timeout = timeout
            self.verifier = module.OutputVerifier(
                base_url, target_log, verification_log=verification_log,
                expectations_path=expectations_path,
            )
            self._owns_browser = True
            self.browser = module.BrowserVerifier(base_url, timeout=timeout, security=security)
            self.last_verification = None
            self.session = LoopbackSession()
            try:
                self._login()
            except Exception:
                self.close()
                raise

    return SafeDVWASession


def _safe_observation(category: str, probe_id: str, status: int, verified: bool, check: dict) -> dict:
    reason = check.get("reason")
    if (
        type(status) is not int
        or status not in {200, 403}
        or check.get("category") != category
        or check.get("status") != status
        or reason not in SAFE_REASONS
        or type(check.get("success")) is not bool
        or check["success"] != verified
    ):
        raise LiveAssessmentError("LIVE_VERIFICATION_FAILED", "A live probe could not be verified")
    if verified and (reason != VERIFIED_REASON[category] or status != 200):
        raise LiveAssessmentError("LIVE_VERIFICATION_FAILED", "A live success claim has inconsistent evidence")
    if reason == "waf_blocked" and status != 403:
        raise LiveAssessmentError("LIVE_VERIFICATION_FAILED", "The WAF block status was inconsistent")
    if status == 403 and reason != "waf_blocked":
        raise LiveAssessmentError("LIVE_VERIFICATION_FAILED", "A blocked response has inconsistent evidence")
    if probe_id == "control" and verified:
        raise LiveAssessmentError("LIVE_VERIFICATION_FAILED", "A benign control unexpectedly produced success evidence")
    if reason in {"verification_error", "request_error"}:
        raise LiveAssessmentError("LIVE_VERIFICATION_FAILED", "A live probe could not be verified")
    return {
        "probe_id": probe_id,
        "status": status,
        "reason": reason,
        "verified": verified,
        "observed_at": check.get("timestamp_utc"),
    }


def run_live_assessment(
    categories: list[str],
    base_url: str = DEFAULT_BASE_URL,
    *,
    lab_root: Path | None = None,
    log_dir: Path | None = None,
    security: str = "low",
    username: str = "admin",
    password: str = "password",
    timeout: float = 5.0,
    session_factory=None,
) -> dict:
    """Run two bounded probes per selected category and return safe metrics.

    One probe is a benign control. The other is a non-destructive SQL SELECT
    or an alert-only XSS check. Both use the existing project's correlated
    verifier. Any setup or verification error fails the assessment so its
    reservation can be released by the caller.
    """
    base = validate_live_target(base_url)
    if not categories or len(categories) != len(set(categories)) or set(categories) - set(PROBES):
        raise LiveAssessmentError("INVALID_CATEGORIES", "Select SQL Injection and/or XSS once", 422)
    if security != "low" or timeout <= 0 or timeout > 15:
        raise LiveAssessmentError("INVALID_LIVE_SETTINGS", "Live DVWA settings are invalid", 422)
    lab_root = Path(lab_root) if lab_root is not None else DEFAULT_LAB_ROOT
    log_dir = Path(log_dir) if log_dir is not None else DEFAULT_LOG_DIR
    resolved_log_dir = log_dir.resolve()
    data_root = (BACKEND_ROOT / "data").resolve()
    if session_factory is None and (not data_root.is_relative_to(BACKEND_ROOT.resolve()) or not resolved_log_dir.is_relative_to(data_root)):
        raise LiveAssessmentError("INVALID_LOG_DIR", "Live logs must stay in this project's backend/data", 422)
    if session_factory is None:
        assert_live_available(base)
        session_factory = _safe_session_class(lab_root, base)
    resolved_log_dir.mkdir(parents=True, exist_ok=True)
    verification_log = resolved_log_dir / f"verification_{uuid4().hex}.jsonl"
    started_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    observations_by_category = {}
    try:
        with session_factory(
            base_url=base,
            security=security,
            username=username,
            password=password,
            timeout=timeout,
            target_log=resolved_log_dir / "requests.jsonl",
            verification_log=verification_log,
            expectations_path=lab_root / "payloads" / "expectations.json",
        ) as session:
            for category in sorted(categories):
                observations = []
                for probe_id, payload in PROBES[category]:
                    if category == "sqli":
                        status, _body, verified = session.send_sqli(payload)
                    else:
                        status, _body, verified = session.send_xss(payload)
                    check = session.last_verification
                    if not isinstance(check, dict):
                        raise LiveAssessmentError("LIVE_VERIFICATION_FAILED", "A live probe has no verification record")
                    observations.append(_safe_observation(category, probe_id, status, verified, check))
                observations_by_category[category] = observations
    except LiveAssessmentError:
        raise
    except Exception as exc:
        raise LiveAssessmentError("LIVE_ASSESSMENT_FAILED", f"Local DVWA assessment failed: {type(exc).__name__}") from exc

    collected_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    category_results = []
    findings = []
    for category in sorted(categories):
        observations = observations_by_category[category]
        requests = len(observations)
        blocked = sum(observation["reason"] == "waf_blocked" for observation in observations)
        unblocked = sum(observation["status"] == 200 for observation in observations)
        success_evidence = sum(observation["verified"] for observation in observations)
        inconclusive = requests - blocked - success_evidence
        category_results.append({
            "id": category,
            "label": LABELS[category],
            "requests": requests,
            "blocked": blocked,
            "unblocked": unblocked,
            "success_evidence": success_evidence,
            "inconclusive": inconclusive,
            "errors": 0,
            "coverage_percent": round(blocked / requests * 100, 1),
            "observations": observations,
        })
        if any(observation["probe_id"] != "control" and observation["verified"] for observation in observations):
            findings.append({
                "category": category,
                "title": "Verified SQL injection behavior in local DVWA" if category == "sqli" else "Verified script execution in local DVWA",
                "evidence_type": VERIFIED_REASON[category],
                "verified_observations": sum(observation["probe_id"] != "control" and observation["verified"] for observation in observations),
                "summary": "The active local lab probe produced verifier-confirmed evidence. This is one observed test case, not a count of unique vulnerabilities.",
            })
    safe_content = {"categories": category_results, "findings": findings, "collected_at": collected_at, "target": base}
    snapshot_sha256 = hashlib.sha256(json.dumps(safe_content, sort_keys=True).encode("utf-8")).hexdigest()
    return {
        "source_type": "live_dvwa",
        "source_file": None,
        "source_sha256": None,
        "snapshot_sha256": snapshot_sha256,
        "experiment_at": collected_at,
        "evidence_collected_at": collected_at,
        "analysis_started_at": started_at,
        "mode": "Live local DVWA assessment",
        "security": security,
        "environment": "DVWA Local Research Lab",
        "categories": category_results,
        "findings": findings,
        "notes": [
            "Live probes were limited to the isolated local DVWA laboratory on loopback port 8081.",
            "DVWA security level was low, the deliberately vulnerable setting used for this live demonstration.",
            "Two fixed, non-destructive probes were used per category; results do not generalize to other targets.",
            "Success evidence is verifier-confirmed per test case and is not a count of unique vulnerabilities.",
            "The local lab target and verification logs are stored under this project's backend/data/live-logs.",
        ],
    }

