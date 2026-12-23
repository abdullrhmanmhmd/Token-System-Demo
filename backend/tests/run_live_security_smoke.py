"""Launch a loopback-only API and perform live black-box security smoke checks."""

import os
from pathlib import Path
import subprocess
import sys
import time

import httpx


backend = Path(__file__).resolve().parents[1]
database = backend / "data" / "security-smoke.db"
database.parent.mkdir(parents=True, exist_ok=True)
env = os.environ.copy()
env.update({
    "JWT_SECRET": "local-security-check-secret-0123456789",
    "SERVICE_API_KEY": "local-security-check-service-0123456789",
    "DEMO_MODE": "true",
    "DATABASE_PATH": str(database),
})
base_url = "http://127.0.0.1:8765"
server = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765"],
    cwd=backend,
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.PIPE,
    text=True,
)
try:
    ready = False
    with httpx.Client(trust_env=False, timeout=1) as client:
        for _ in range(50):
            if server.poll() is not None:
                break
            try:
                ready = client.get(base_url + "/health").status_code == 200
            except httpx.RequestError:
                pass
            if ready:
                break
            time.sleep(0.2)
    if not ready:
        print("Local API did not become ready", server.stderr.read(), file=sys.stderr)
        raise SystemExit(1)
    result = subprocess.run([sys.executable, str(backend / "tests" / "live_security_smoke.py"), base_url], cwd=backend, env=env)
    raise SystemExit(result.returncode)
finally:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)

