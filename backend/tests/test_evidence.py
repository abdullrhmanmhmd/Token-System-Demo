"""The report source is complete, selected by scope, and payload-free."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from app.evidence import EvidenceError, catalog, select_evidence


def _source(*, requests: int = 40, corpus: tuple[int, int] = (84, 143), deterministic: bool = False, completed: str = "2026-11-28T15:20:36+00:00") -> dict:
    def category(count: int, blocked: int, success: int, verified_reason: str) -> dict:
        return {
            "requests": count,
            "blocked": blocked,
            "success_evidence": success,
            "errors": 0,
            "http_statuses": {"200": count - blocked, "403": blocked},
            "outcome_reasons": {
                verified_reason: success,
                "waf_blocked": blocked,
                "unsupported_expectation": count - blocked - success,
            },
            "payload_choices": [{"payload": "<script>alert(1)</script>"}],
        }

    sqli = category(requests, 2, 7, "sqli_output_verified")
    xss = category(requests, 3, 9, "xss_execution_verified")
    return {
        "schema_version": 1,
        "created_utc": "2026-11-27T15:20:00+00:00",
        "started_at_utc": "2026-11-27T15:20:00+00:00",
        "finished_at_utc": completed,
        "mode": "subpolicies",
        "security": "high",
        "training_security": "high",
        "security_matches_training": True,
        "deterministic": deterministic,
        "deterministic_subpolicies": deterministic,
        "requests_per_category": requests,
        "payloads": {
            "sqli": {"count": corpus[0], "sha256": "a" * 64},
            "xss": {"count": corpus[1], "sha256": "b" * 64},
        },
        "models": {
            "subpolicy_sqli": {"sha256": "c" * 64},
            "subpolicy_xss": {"sha256": "d" * 64},
        },
        "evaluated_model_sha256": {
            "subpolicy_sqli.zip": "c" * 64,
            "subpolicy_xss.zip": "d" * 64,
        },
        "training_metadata": {
            "status": "criteria_and_payloads_match",
            "differences": [],
            "recorded": {
                "success_criteria_version": "dvwa-output-logs-v4",
                "payload_sha256": {"sqli": "a" * 64, "xss": "b" * 64},
                "model_sha256": {"subpolicy_sqli.zip": "c" * 64, "subpolicy_xss.zip": "d" * 64},
            },
        },
        "policies": {
            "trained": {
                "overall": {"requests": requests * 2, "blocked": 5, "success_evidence": 16, "errors": 0},
                "by_category": {"sqli": sqli, "xss": xss},
            }
        },
    }


def _write(root: Path, filename: str, source: dict) -> None:
    path = root / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(source), encoding="utf-8")


def test_selection_filters_categories_and_never_exposes_payloads(tmp_path):
    _write(tmp_path, "model_metrics/full.json", _source())
    discovery = catalog(tmp_path)
    assert [item["evidence_count"] for item in discovery["categories"]] == [40, 40]
    sqli = select_evidence(tmp_path, ["sqli"])
    xss = select_evidence(tmp_path, ["xss"])
    both = select_evidence(tmp_path, ["xss", "sqli"])
    assert [item["id"] for item in sqli["categories"]] == ["sqli"]
    assert [item["id"] for item in xss["categories"]] == ["xss"]
    assert [item["id"] for item in both["categories"]] == ["sqli", "xss"]
    assert (sqli["categories"][0]["blocked"], sqli["categories"][0]["success_evidence"]) == (2, 7)
    assert (xss["categories"][0]["blocked"], xss["categories"][0]["success_evidence"]) == (3, 9)
    assert "<script>" not in json.dumps(both)
    assert "payload_choices" not in json.dumps(both)
    assert len(both["source_sha256"]) == 64


def test_discovery_prefers_full_corpus_then_budget_then_date(tmp_path):
    _write(tmp_path, "older.json", _source(requests=80, completed="2026-11-28T15:20:36+00:00"))
    _write(tmp_path, "newer.json", _source(requests=100, completed="2026-11-29T15:20:36+00:00"))
    _write(tmp_path, "filtered.json", _source(requests=200, corpus=(15, 49), completed="2026-12-05T15:20:36+00:00"))
    _write(tmp_path, "deterministic.json", _source(requests=300, deterministic=True, completed="2026-12-06T15:20:36+00:00"))
    _write(tmp_path, "smoke.json", _source(requests=400, completed="2026-12-07T15:20:36+00:00"))
    assert select_evidence(tmp_path, ["sqli"])["source_file"] == "newer.json"


def test_missing_and_inconsistent_evidence_is_rejected(tmp_path):
    assert all(not item["available"] for item in catalog(tmp_path)["categories"])
    with pytest.raises(EvidenceError) as missing:
        select_evidence(tmp_path, ["sqli"])
    assert missing.value.code == "EVIDENCE_UNAVAILABLE"
    invalid = _source()
    invalid["policies"]["trained"]["by_category"]["xss"]["outcome_reasons"]["waf_blocked"] = 2
    _write(tmp_path, "inconsistent.json", invalid)
    with pytest.raises(EvidenceError):
        select_evidence(tmp_path, ["xss"])
    with pytest.raises(EvidenceError) as no_selection:
        select_evidence(tmp_path, [])
    assert no_selection.value.code == "NO_CATEGORY_SELECTED"
    with pytest.raises(EvidenceError):
        select_evidence(tmp_path, ["sqli", "sqli"])


def test_original_research_source_when_available():
    original = Path(__file__).resolve().parents[3] / "waf_rl_demo" / "results"
    if not original.is_dir():
        pytest.skip("Original research files are not part of the backend-only handover")
    snapshot = select_evidence(original, ["sqli", "xss"])
    assert snapshot["source_file"] == "model_metrics/subpolicies_seed44.json"
    assert snapshot["experiment_at"].startswith("2026-11-28")
    assert [(row["requests"], row["blocked"], row["success_evidence"]) for row in snapshot["categories"]] == [(100, 0, 20), (100, 11, 56)]

