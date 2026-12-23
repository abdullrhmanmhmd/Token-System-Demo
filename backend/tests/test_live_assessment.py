"""Live assessment accounting from simulated verifier outcomes, without traffic."""

import json

import pytest

from app.live_assessment import LiveAssessmentError, run_live_assessment, validate_live_target


class FakeSession:
    def __init__(self, *, fail=False, **kwargs):
        self.fail = fail
        self.kwargs = kwargs
        self.last_verification = None
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, _type, _value, _traceback):
        return False

    def send_sqli(self, payload):
        self.calls.append("sqli")
        if self.fail:
            reason, verified = "verification_error", False
        elif payload == "1":
            reason, verified = "no_success_evidence", False
        else:
            reason, verified = "sqli_output_verified", True
        self.last_verification = {"category": "sqli", "status": 200, "reason": reason, "success": verified, "timestamp_utc": "2026-12-21T00:00:00+00:00", "payload": payload}
        return 200, "raw target response that must not leave the verifier", verified

    def send_xss(self, payload):
        self.calls.append("xss")
        reason, verified = ("unsupported_expectation", False) if payload == "sentinel-control" else ("xss_execution_verified", True)
        self.last_verification = {"category": "xss", "status": 200, "reason": reason, "success": verified, "timestamp_utc": "2026-12-21T00:00:00+00:00", "payload": payload}
        return 200, "raw target response that must not leave the verifier", verified


def test_live_target_is_restricted_to_dedicated_loopback_port():
    assert validate_live_target("http://127.0.0.1:8081/") == "http://127.0.0.1:8081"
    for address in (
        "http://example.org:8081", "http://127.0.0.1:8080", "http://127.0.0.1:8081/other",
        "http://127.0.0.1:8081/?x=1", "http://user:pass@127.0.0.1:8081", "https://127.0.0.1:8081",
        "http://127.0.0.1:invalid",
    ):
        with pytest.raises(LiveAssessmentError) as caught:
            validate_live_target(address)
        assert caught.value.code == "INVALID_LIVE_TARGET"


def test_selected_categories_control_safe_live_results(tmp_path):
    created = []

    def factory(**kwargs):
        item = FakeSession(**kwargs)
        created.append(item)
        return item

    sql_only = run_live_assessment(["sqli"], log_dir=tmp_path, session_factory=factory)
    assert [item["id"] for item in sql_only["categories"]] == ["sqli"]
    assert created[0].calls == ["sqli", "sqli"]
    assert sql_only["categories"][0]["requests"] == 2
    assert sql_only["categories"][0]["success_evidence"] == 1
    assert sql_only["categories"][0]["inconclusive"] == 1
    assert sql_only["source_type"] == "live_dvwa"
    assert sql_only["experiment_at"] == sql_only["evidence_collected_at"]
    serialized = json.dumps(sql_only)
    assert "<script>" not in serialized
    assert "OR '1'='1" not in serialized
    assert "raw target response" not in serialized

    both = run_live_assessment(["xss", "sqli"], log_dir=tmp_path, session_factory=factory)
    assert [item["id"] for item in both["categories"]] == ["sqli", "xss"]
    assert both["categories"][1]["success_evidence"] == 1
    assert {finding["category"] for finding in both["findings"]} == {"sqli", "xss"}


def test_verification_failure_fails_assessment(tmp_path):
    with pytest.raises(LiveAssessmentError) as caught:
        run_live_assessment(["sqli"], log_dir=tmp_path, session_factory=lambda **kwargs: FakeSession(fail=True, **kwargs))
    assert caught.value.code == "LIVE_VERIFICATION_FAILED"


def test_invalid_selection_never_starts_a_session(tmp_path):
    def impossible_factory(**kwargs):
        raise AssertionError("No session should start")

    for selected in ([], ["sqli", "sqli"], ["unknown"]):
        with pytest.raises(LiveAssessmentError) as caught:
            run_live_assessment(selected, log_dir=tmp_path, session_factory=impossible_factory)
        assert caught.value.code == "INVALID_CATEGORIES"

