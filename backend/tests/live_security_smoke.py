"""Run authorized black-box checks against a locally running demo API.

Usage: python tests/live_security_smoke.py http://127.0.0.1:8765
This creates random demo accounts and billing records in the target database.
"""

import sys
from uuid import uuid4

import httpx


base_url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
checks = []


def check(name: str, condition: bool) -> None:
    checks.append((name, condition))
    print(("PASS" if condition else "FAIL") + " " + name)


with httpx.Client(base_url=base_url, timeout=10, trust_env=False) as client:
    check("live health", client.get("/health").status_code == 200)
    check("wallet requires bearer", client.get("/tokens/me").status_code == 401)
    email = f"smoke-{uuid4().hex}@example.edu"
    password = "correct-horse-battery"
    created = client.post("/auth/register", json={"email": email, "password": password})
    check("registration", created.status_code == 201)
    if created.status_code != 201:
        raise SystemExit(1)
    token = created.json()["access_token"]
    auth = {"Authorization": "Bearer " + token}
    segments = token.split(".")
    segments[2] = ("a" if segments[2][0] != "a" else "b") + segments[2][1:]
    bad_auth = {"Authorization": "Bearer " + ".".join(segments)}
    check("tampered JWT rejected", client.get("/tokens/me", headers=bad_auth).status_code == 401)
    check("wrong password rejected", client.post("/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401)
    cors = client.get("/tokens/pricing", headers={"Origin": "https://untrusted.example"})
    check("untrusted origin receives no CORS allow header", "access-control-allow-origin" not in cors.headers)
    check("unknown category rejected", client.post("/tokens/estimate", json={"categories": ["../other"]}).status_code == 422)
    check("duplicate category rejected", client.post("/tokens/estimate", json={"categories": ["sqli", "sqli"]}).status_code == 422)
    check("client price override rejected", client.post("/tokens/estimate", json={"categories": ["sqli"], "cost": 0}).status_code == 422)
    key = "security-" + uuid4().hex
    body = {"categories": ["sqli"], "idempotency_key": key}
    held = client.post("/tokens/reserve", headers=auth, json=body)
    check("reservation created", held.status_code == 200)
    if held.status_code != 200:
        raise SystemExit(1)
    duplicate = client.post("/tokens/reserve", headers=auth, json=body)
    check("duplicate request returns same reservation", duplicate.status_code == 200 and duplicate.json()["reservation_id"] == held.json()["reservation_id"])
    mismatch = client.post("/tokens/reserve", headers=auth, json={"categories": ["xss"], "idempotency_key": key})
    check("idempotency key cannot change payload", mismatch.status_code == 409)
    reservation_id = held.json()["reservation_id"]
    settle = {"reservation_id": reservation_id, "idempotency_key": "settle-" + uuid4().hex}
    check("browser bearer cannot commit", client.post("/tokens/commit", headers=auth, json=settle).status_code == 403)
    check("incorrect service key cannot commit", client.post("/tokens/commit", headers={"X-Service-Key": "wrong"}, json=settle).status_code == 403)
    other = client.post("/auth/register", json={"email": f"other-{uuid4().hex}@example.edu", "password": password})
    other_auth = {"Authorization": "Bearer " + other.json()["access_token"]}
    cross_user = client.post("/demo/settle", headers=other_auth, json={**settle, "outcome": "success"})
    check("other user cannot settle reservation", cross_user.status_code == 404)
    failure = client.post("/demo/settle", headers=auth, json={**settle, "outcome": "failure"})
    check("failure releases hold", failure.status_code == 200 and failure.json()["status"] == "released")
    wallet = client.get("/tokens/me", headers=auth).json()
    check("failed operation keeps original balance", wallet["balance"] == 100 and wallet["available"] == 100)
    insufficient = client.post("/demo/insufficient", headers=auth, json={"idempotency_key": "insuff-" + uuid4().hex})
    check("insufficient scenario uses real 409", insufficient.status_code == 409 and insufficient.json()["error"]["code"] == "INSUFFICIENT_BALANCE")
    reports = client.get("/reports", headers=auth)
    check("reports are aggregate historical summaries", reports.status_code == 200 and "payload_choices" not in reports.text and all(item["label"] == "Historical research result" for item in reports.json()["items"]))
    check("arbitrary report path denied", client.get("/reports/secret", headers=auth).status_code == 404)

failed = [name for name, passed in checks if not passed]
print(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
raise SystemExit(1 if failed else 0)

