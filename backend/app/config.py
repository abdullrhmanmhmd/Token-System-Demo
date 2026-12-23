"""Runtime configuration. Secrets are required; .env is loaded only for local use."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


BACKEND_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database_path: Path
    jwt_secret: str
    service_api_key: str
    demo_mode: bool
    research_results_dir: Path
    cors_origins: tuple[str, ...]
    reservation_minutes: int = 15
    live_assessment_enabled: bool = False
    live_dvwa_base_url: str = "http://127.0.0.1:8081"
    live_log_dir: Path | None = None
    dvwa_username: str = "admin"
    dvwa_password: str = "password"
    live_lab_root: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(BACKEND_ROOT / ".env", override=False)
        database = Path(os.getenv("DATABASE_PATH", "./data/tokens.db"))
        research = Path(os.getenv("RESEARCH_RESULTS_DIR", "../../waf_rl_demo/results"))
        if not database.is_absolute():
            database = (BACKEND_ROOT / database).resolve()
        if not research.is_absolute():
            research = (BACKEND_ROOT / research).resolve()
        jwt_secret = os.getenv("JWT_SECRET", "")
        service_key = os.getenv("SERVICE_API_KEY", "")
        if len(jwt_secret) < 32 or len(service_key) < 32:
            raise RuntimeError("JWT_SECRET and SERVICE_API_KEY must each be at least 32 characters")
        demo_mode = os.getenv("DEMO_MODE", "false").lower() in {"true", "1", "yes"}
        origins = tuple(origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if origin.strip())
        live_enabled = os.getenv("LIVE_ASSESSMENT_ENABLED", "false").lower() in {"true", "1", "yes"}
        live_log_dir = Path(os.getenv("LIVE_LOG_DIR", "./data/live-logs"))
        if not live_log_dir.is_absolute():
            live_log_dir = (BACKEND_ROOT / live_log_dir).resolve()
        live_lab_root = Path(os.getenv("LIVE_LAB_ROOT", "../../waf_rl_demo"))
        if not live_lab_root.is_absolute():
            live_lab_root = (BACKEND_ROOT / live_lab_root).resolve()
        return cls(
            database, jwt_secret, service_key, demo_mode, research, origins,
            live_assessment_enabled=live_enabled,
            live_dvwa_base_url=os.getenv("LIVE_DVWA_BASE_URL", "http://127.0.0.1:8081"),
            live_log_dir=live_log_dir,
            dvwa_username=os.getenv("DVWA_USERNAME", "admin"),
            dvwa_password=os.getenv("DVWA_PASSWORD", "password"),
            live_lab_root=live_lab_root,
        )

