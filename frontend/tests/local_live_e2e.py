"""Optional Chrome UI check of trained PPO assessment against local DVWA/WAF.

Run from frontend/: python tests/local_live_e2e.py after lab setup.
Requires Python Playwright, Chrome and the initialized DVWA/WAF Docker lab.
The backend uses a disposable database and leaves original research files alone.
"""

from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import httpx
from playwright.sync_api import sync_playwright, expect


frontend = Path(__file__).resolve().parents[1]
project = frontend.parent
backend = project / "backend"
python_backend = backend / ".venv" / "Scripts" / "python.exe"
chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
if not python_backend.is_file() or not chrome.is_file():
    raise SystemExit("Backend virtual environment and installed Chrome are required")


def wait_ready(url: str, process: subprocess.Popen) -> None:
    with httpx.Client(timeout=1, trust_env=False) as client:
        for _ in range(80):
            if process.poll() is not None:
                raise RuntimeError(f"Server exited before {url} became ready")
            try:
                if client.get(url).status_code == 200:
                    return
            except httpx.RequestError:
                pass
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}")


with tempfile.TemporaryDirectory(prefix="sentinel-live-ui-check-") as directory:
    temporary = Path(directory)
    screenshot_dir = Path(os.environ.get("SENTINEL_SCREENSHOT_DIR", str(temporary)))
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    if not temporary.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError("Unexpected test directory")
    env = os.environ.copy()
    env.update({
        "DATABASE_PATH": str(temporary / "ui-test.db"),
        "JWT_SECRET": "frontend-e2e-jwt-secret-0123456789",
        "SERVICE_API_KEY": "frontend-e2e-service-secret-0123456789",
        "RESEARCH_RESULTS_DIR": str(project.parent / "waf_rl_demo" / "results"),
        "CORS_ORIGINS": "http://127.0.0.1:5173,http://localhost:5173",
        "DEMO_MODE": "false",
        "LIVE_ASSESSMENT_ENABLED": "true",
        "LIVE_DVWA_BASE_URL": "http://127.0.0.1:8081",
        "LIVE_LAB_ROOT": str(project.parent / "waf_rl_demo"),
        "LIVE_LOG_DIR": str(backend / "data" / "live-logs"),
    })
    api_server = subprocess.Popen(
        [str(python_backend), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=backend, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    web_server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "5173", "--bind", "127.0.0.1"],
        cwd=frontend / "dist", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        wait_ready("http://127.0.0.1:8000/health", api_server)
        wait_ready("http://127.0.0.1:5173/", web_server)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, executable_path=str(chrome), args=["--no-sandbox"])
            context = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto("http://127.0.0.1:5173/", wait_until="networkidle")
            page.get_by_role("button", name="Create an account").click()
            page.get_by_label("Email address").fill(f"ui-{uuid4().hex}@example.edu")
            page.locator("#password").fill("correct-horse-battery")
            page.get_by_role("button", name="Create account").click()
            expect(page.get_by_role("heading", name="Security overview")).to_be_visible(timeout=10000)
            page.get_by_role("button", name="New Assessment").click()
            expect(page.get_by_role("heading", name="New Assessment")).to_be_visible()
            page.locator("button.mode-card").filter(has_text="Live Assessment").click()
            expect(page.locator(".mode-note")).to_contain_text("DVWA security level: high", timeout=20000)
            expect(page.locator(".model-summary-ready")).to_contain_text("Model bundle ready", timeout=20000)
            page.locator(".assessment-category").filter(has_text="SQL injection").click()
            page.locator(".assessment-category").filter(has_text="XSS").click()
            start = page.get_by_role("button", name="Start Live Assessment — 10 Tokens")
            expect(start).to_be_enabled(timeout=10000)
            start.click()
            expect(page.get_by_role("heading", name="Report ready")).to_be_visible(timeout=120000)
            stages = page.locator(".stage-list .stage-row strong").all_text_contents()
            assert "Loading trained PPO policies" in stages, stages
            assert "Running PPO inference" in stages, stages
            assert "Evaluating the local DVWA and WAF" in stages, stages
            assert "Verifying observed responses" in stages, stages
            page.get_by_role("button", name="Load trace").click()
            expect(page.locator(".developer-trace tbody tr").first).to_be_visible(timeout=10000)
            page.get_by_role("button", name="View completed report").click()
            expect(page.locator(".live-execution-panel")).to_contain_text("PPO", timeout=10000)
            expect(page.locator(".live-policy-row")).to_have_count(3)
            expect(page.locator(".report-disclaimer")).to_contain_text("high security level")
            expect(page.locator(".findings-panel")).to_be_visible()
            page.screenshot(path=str(screenshot_dir / "ppo-live-report.png"), full_page=True)
            with page.expect_download() as download_info:
                page.get_by_role("button", name="Download PDF").click()
            downloaded = temporary / "report.pdf"
            download_info.value.save_as(downloaded)
            assert downloaded.read_bytes().startswith(b"%PDF")
            page.reload(wait_until="networkidle")
            expect(page.locator(".live-execution-panel")).to_contain_text("PPO", timeout=10000)
            page.get_by_role("button", name="Token Wallet").click()
            expect(page.get_by_text("90 tokens", exact=True).first).to_be_visible(timeout=10000)
            assert not errors, errors
            print("PPO frontend flow passed: registration, policy inference, saved trace/report, PDF, refresh, 90-token wallet")
            print("Screenshot:", screenshot_dir / "ppo-live-report.png")
            browser.close()
    finally:
        for process in (web_server, api_server):
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
