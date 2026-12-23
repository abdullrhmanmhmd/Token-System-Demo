"""Read-only selection of completed DVWA research evidence.

Only schema-1, high-security, v4 subpolicy evaluations over the original
SQLi/XSS payload corpus are compatible. A candidate must be complete,
non-deterministic, internally consistent, and carry matching training,
payload, and model hashes. The scanner discovers files in the configured
results folder and its model_metrics child folder; no report filenames are
hard-coded. Raw traces and payloads are never returned.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


ENVIRONMENT = "DVWA Local Research Lab"
ASSESSMENT_MODE = "Completed Research Evidence Analysis"
MIN_CORPUS = {"sqli": 84, "xss": 143}
CATEGORY_ORDER = ("sqli", "xss")
CATEGORY_INFO = {
    "sqli": (
        "SQL Injection",
        "Review recorded SQL injection test outcomes from the completed local DVWA experiment.",
    ),
    "xss": (
        "Cross-Site Scripting (XSS)",
        "Review recorded cross-site scripting test outcomes from the completed local DVWA experiment.",
    ),
}
MAX_SOURCE_BYTES = 10_000_000


class EvidenceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 422):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


@dataclass(frozen=True)
class _Candidate:
    source_file: str
    source_sha256: str
    experiment_at: str
    finished: datetime
    corpus_counts: tuple[int, int]
    category_counts: tuple[int, int]
    categories: dict[str, dict[str, Any]]

    @property
    def rank(self) -> tuple[int, int, int, datetime]:
        # Broadest source corpus first, then a balanced per-category request
        # budget, then recency. A short smoke run cannot outrank a full run.
        return (
            sum(self.corpus_counts),
            min(self.category_counts),
            sum(self.category_counts),
            self.finished,
        )


def _count(value: object, *, positive: bool = False) -> int:
    if type(value) is not int or value < (1 if positive else 0):
        raise ValueError("Invalid non-negative count")
    return value


def _digest(value: object) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
        raise ValueError("Invalid SHA-256 digest")
    return value


def _completed_at(source: dict) -> tuple[str, datetime]:
    value = source["finished_at_utc"]
    if not isinstance(value, str):
        raise ValueError("Missing completion time")
    finished = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if finished.tzinfo is None:
        raise ValueError("Naive completion time")
    finished = finished.astimezone(timezone.utc)
    started_value = source.get("started_at_utc") or source.get("created_utc")
    if not isinstance(started_value, str):
        raise ValueError("Missing start time")
    started = datetime.fromisoformat(started_value.replace("Z", "+00:00"))
    if started.tzinfo is None or started.astimezone(timezone.utc) > finished:
        raise ValueError("Invalid experiment chronology")
    return value, finished


def _validated_category(category: str, metrics: object) -> dict[str, Any]:
    if not isinstance(metrics, dict):
        raise ValueError("Missing category metrics")
    requests = _count(metrics["requests"], positive=True)
    blocked = _count(metrics["blocked"])
    success = _count(metrics["success_evidence"])
    errors = _count(metrics["errors"])
    if blocked + success + errors > requests:
        raise ValueError("Overlapping category outcome counts")

    statuses = metrics["http_statuses"]
    reasons = metrics["outcome_reasons"]
    if not isinstance(statuses, dict) or not isinstance(reasons, dict):
        raise ValueError("Missing outcome partitions")
    if sum(_count(value) for value in statuses.values()) != requests:
        raise ValueError("HTTP status partition is incomplete")
    if sum(_count(value) for value in reasons.values()) != requests:
        raise ValueError("Outcome reason partition is incomplete")
    if _count(statuses.get("403", 0)) != blocked:
        raise ValueError("Blocked count conflicts with status codes")
    if _count(reasons.get("waf_blocked", 0)) != blocked:
        raise ValueError("Blocked count conflicts with outcome reasons")
    verified_reason = "sqli_output_verified" if category == "sqli" else "xss_execution_verified"
    if _count(reasons.get(verified_reason, 0)) != success:
        raise ValueError("Verified count conflicts with outcome reasons")
    if errors:
        # The completed source schema does not separate error statuses from
        # unblocked outcomes sufficiently for a safe derived count.
        unblocked = None
        inconclusive = None
    else:
        # These v4 reports use HTTP 200 for unblocked and 403 for WAF blocked.
        unblocked = _count(statuses.get("200", 0)) if set(statuses) <= {"200", "403"} else None
        inconclusive = requests - blocked - success
    if unblocked is not None and unblocked + blocked != requests:
        raise ValueError("Unblocked count conflicts with request count")
    return {
        "id": category,
        "label": CATEGORY_INFO[category][0],
        "requests": requests,
        "blocked": blocked,
        "unblocked": unblocked,
        "success_evidence": success,
        "inconclusive": inconclusive,
        "errors": errors,
        "coverage_percent": round(blocked * 100 / requests, 1),
    }


def _load_candidate(root: Path, path: Path) -> _Candidate | None:
    try:
        # The configured directory is trusted, but do not follow a symlink
        # outside it or read unexpectedly large generated traces.
        if not path.resolve().is_relative_to(root.resolve()) or path.stat().st_size > MAX_SOURCE_BYTES:
            return None
        raw = path.read_bytes()
        source = json.loads(raw)
        if not isinstance(source, dict):
            return None
        if source.get("schema_version") != 1 or source.get("mode") != "subpolicies":
            return None
        if source.get("security") != "high" or source.get("training_security") != "high":
            return None
        if source.get("security_matches_training") is not True:
            return None
        if source.get("deterministic") is not False or source.get("deterministic_subpolicies") is not False:
            return None
        metadata = source["training_metadata"]
        if metadata["status"] != "criteria_and_payloads_match" or metadata.get("differences") != []:
            return None
        recorded = metadata["recorded"]
        if recorded["success_criteria_version"] != "dvwa-output-logs-v4":
            return None
        experiment_at, finished = _completed_at(source)

        corpus: dict[str, int] = {}
        for category in CATEGORY_ORDER:
            payload = source["payloads"][category]
            corpus[category] = _count(payload["count"], positive=True)
            if corpus[category] < MIN_CORPUS[category]:
                return None
            if _digest(payload["sha256"]) != _digest(recorded["payload_sha256"][category]):
                return None
            model_name = f"subpolicy_{category}.zip"
            evaluated_hash = _digest(source["evaluated_model_sha256"][model_name])
            if evaluated_hash != _digest(source["models"][f"subpolicy_{category}"]["sha256"]):
                return None
            if evaluated_hash != _digest(recorded["model_sha256"][model_name]):
                return None

        trained = source["policies"]["trained"]
        metrics = {category: _validated_category(category, trained["by_category"][category]) for category in CATEGORY_ORDER}
        overall = trained["overall"]
        for key, metric_key in (
            ("requests", "requests"),
            ("blocked", "blocked"),
            ("success_evidence", "success_evidence"),
            ("errors", "errors"),
        ):
            if _count(overall[key]) != sum(metrics[category][metric_key] for category in CATEGORY_ORDER):
                raise ValueError("Overall and category metrics disagree")
        declared_budget = source.get("requests_per_category")
        if declared_budget is not None and _count(declared_budget, positive=True) != metrics["sqli"]["requests"]:
            return None
        if metrics["sqli"]["requests"] != metrics["xss"]["requests"]:
            return None
        return _Candidate(
            source_file=path.relative_to(root).as_posix(),
            source_sha256=hashlib.sha256(raw).hexdigest(),
            experiment_at=experiment_at,
            finished=finished,
            corpus_counts=(corpus["sqli"], corpus["xss"]),
            category_counts=(metrics["sqli"]["requests"], metrics["xss"]["requests"]),
            categories=metrics,
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, OverflowError):
        return None


def _candidates(root: Path) -> list[_Candidate]:
    if not root.is_dir():
        return []
    paths = sorted(root.glob("*.json")) + sorted((root / "model_metrics").glob("*.json"))
    candidates = []
    for path in paths:
        if "smoke" in path.name.lower():
            continue
        candidate = _load_candidate(root, path)
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def _best(root: Path) -> _Candidate | None:
    candidates = _candidates(root)
    return max(candidates, key=lambda candidate: candidate.rank) if candidates else None


def catalog(root: Path) -> dict:
    """Describe available category evidence for the assessment form."""
    chosen = _best(root)
    categories = []
    for category in CATEGORY_ORDER:
        label, description = CATEGORY_INFO[category]
        categories.append({
            "id": category,
            "label": label,
            "description": description,
            "available": chosen is not None,
            "evidence_count": chosen.categories[category]["requests"] if chosen else 0,
            "experiment_at": chosen.experiment_at if chosen else None,
            "source_file": chosen.source_file if chosen else None,
        })
    return {"environment": ENVIRONMENT, "assessment_mode": ASSESSMENT_MODE, "categories": categories}


def select_evidence(root: Path, categories: list[str]) -> dict:
    """Return only validated aggregate values for the selected categories."""
    if not categories:
        raise EvidenceError("NO_CATEGORY_SELECTED", "Select at least one assessment category")
    if len(categories) != len(set(categories)):
        raise EvidenceError("DUPLICATE_CATEGORY", "Each assessment category may be selected once")
    if any(category not in CATEGORY_INFO for category in categories):
        raise EvidenceError("UNKNOWN_CATEGORY", "Unknown assessment category")
    chosen = _best(root)
    if chosen is None:
        raise EvidenceError("EVIDENCE_UNAVAILABLE", "No compatible completed research evidence is available")
    selected = [category for category in CATEGORY_ORDER if category in categories]
    return {
        "source_file": chosen.source_file,
        "source_sha256": chosen.source_sha256,
        "experiment_at": chosen.experiment_at,
        "mode": "Completed Research Evidence Analysis",
        "security": "high",
        "categories": [dict(chosen.categories[category]) for category in selected],
        "notes": [
            "Read-only aggregate evidence from a completed local DVWA research experiment.",
            "Success evidence counts observations, not unique vulnerabilities or confirmed risk scores.",
            "Inconclusive counts group source outcomes without verified success or WAF blocking; they do not prove safety.",
            "Coverage is the share of recorded requests blocked by the WAF in this source run, not a general protection guarantee.",
            "No live attack or assessment agent was run to produce this historical evidence analysis.",
        ],
    }

