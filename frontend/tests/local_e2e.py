"""Optional local Chrome check of the built UI against a disposable API database.

Run from frontend/: python tests/local_e2e.py
Requires Python Playwright and an installed Chrome browser. No original research
files are modified; the backend reads them and stores test users in a temp DB.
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


with tempfile.TemporaryDirectory(prefix="sentinel-ui-check-") as directory:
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
            page.screenshot(path=str(screenshot_dir / "dashboard.png"), full_page=True)
            page.get_by_role("button", name="New Assessment").click()
            expect(page.get_by_role("heading", name="New Assessment")).to_be_visible()
            page.locator(".assessment-category").filter(has_text="SQL injection").click()
            start = page.get_by_role("button", name="Start Report Analysis — 6 Tokens")
            expect(start).to_be_enabled(timeout=10000)
            start.click()
            expect(page.get_by_role("heading", name="Report ready")).to_be_visible(timeout=20000)
            page.get_by_role("button", name="View completed report").click()
            expect(page.get_by_text("Selected evidence only")).to_be_visible(timeout=10000)
            assert page.locator(".breakdown-card").count() == 1
            assert "sql injection" in page.locator(".breakdown-card").inner_text().lower()
            assert "xss" not in page.locator(".breakdown-card").inner_text().lower()
            page.screenshot(path=str(screenshot_dir / "report.png"), full_page=True)
            with page.expect_download() as download_info:
                page.get_by_role("button", name="Download PDF").click()
            downloaded = temporary / "report.pdf"
            download_info.value.save_as(downloaded)
            assert downloaded.read_bytes().startswith(b"%PDF")
            page.reload(wait_until="networkidle")
            expect(page.get_by_text("Selected evidence only")).to_be_visible(timeout=10000)
            page.get_by_role("button", name="Token Wallet").click()
            expect(page.get_by_text("94 tokens", exact=True).first).to_be_visible(timeout=10000)
            page.get_by_role("button", name="Research Analytics").click()
            expect(page.get_by_role("heading", name="Research Analytics")).to_be_visible()
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("button", name="Open navigation").click()
            page.get_by_role("button", name="Dashboard").click()
            expect(page.get_by_role("heading", name="Security overview")).to_be_visible()
            page.wait_for_timeout(400)  # Wait for the sidebar closing transition before capturing layout.
            page.screenshot(path=str(screenshot_dir / "mobile-dashboard.png"), full_page=True)
            page.screenshot(path=str(screenshot_dir / "mobile-viewport.png"))
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
            assert not errors, errors
            print("Frontend flow passed: register, select SQLi, complete, saved report, PDF, refresh, wallet, research, mobile layout")
            print("Screenshots:", screenshot_dir / "dashboard.png", screenshot_dir / "report.png", screenshot_dir / "mobile-dashboard.png")
            browser.close()
    finally:
        for process in (web_server, api_server):
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
