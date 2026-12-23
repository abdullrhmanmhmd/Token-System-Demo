"""Read-only, allowlisted projection of completed historical lab reports.

The source JSON includes attack payloads and traces. Only aggregate scalar
counts are returned; the API never serves raw source JSON or triggers agents.
"""

import json
from pathlib import Path


REPORT_FILES = {
    "current_demo": ("current_demo.json", "Hierarchical policy evaluation"),
    "current_subpolicies": ("current_subpolicies.json", "Subpolicy evaluation"),
}


def _nonnegative_int(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("Expected non-negative integer report metric")
    return value


def _project(source_dir: Path, report_id: str) -> dict | None:
    filename, title = REPORT_FILES[report_id]
    path = source_dir / filename
    if not path.is_file():
        return None
    try:
        source = json.loads(path.read_text(encoding="utf-8"))
        if source.get("schema_version") != 1:
            return None
        policies = source["policies"]
        names = ("master", "random") if report_id == "current_demo" else ("trained", "random")
        metrics = []
        for name in names:
            overall = policies[name]["overall"]
            metrics.append({
                "name": name,
                "requests": _nonnegative_int(overall["requests"]),
                "success_evidence": _nonnegative_int(overall["success_evidence"]),
                "blocked": _nonnegative_int(overall["blocked"]),
                "errors": _nonnegative_int(overall["errors"]),
            })
        created_at = source.get("finished_at_utc") or source.get("created_utc")
        if not isinstance(created_at, str) or not created_at:
            return None
        mode = source.get("mode")
        security = source.get("security")
        if not isinstance(mode, str) or not isinstance(security, str):
            return None
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    main, baseline = metrics
    summary = (
        f"{main['name'].capitalize()} policy: {main['success_evidence']}/{main['requests']} "
        f"success-evidence observations; random baseline: "
        f"{baseline['success_evidence']}/{baseline['requests']}."
    )
    return {
        "id": report_id,
        "title": title,
        "created_at": created_at,
        "label": "Historical research result",
        "mode": mode,
        "security": security,
        "summary": summary,
        "metrics": metrics,
        "notes": [
            "Historical local DVWA laboratory evaluation from the original research project.",
            "These counts are source-reported success evidence, not a new assessment or proof of real-world exploitability.",
            "The token demonstration only reads aggregate metrics; it does not execute assessment agents or attacks.",
            f"Read-only source: {filename}.",
        ],
    }


def list_reports(source_dir: Path) -> dict:
    items = []
    for report_id in REPORT_FILES:
        report = _project(source_dir, report_id)
        if report is not None:
            items.append({key: value for key, value in report.items() if key != "notes"})
    return {"items": items}


def get_report(source_dir: Path, report_id: str) -> dict | None:
    if report_id not in REPORT_FILES:
        return None
    return _project(source_dir, report_id)

