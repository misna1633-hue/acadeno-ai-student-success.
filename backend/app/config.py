import os
from pathlib import Path


def _load_env():
    """Tiny .env loader (backend/.env or project-root/.env); real environment variables win."""
    for p in (Path(__file__).resolve().parents[1] / ".env", Path(__file__).resolve().parents[2] / ".env"):
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    v = v.split(" #")[0]
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()


class Settings:
    DATABASE_URL = os.getenv("DATABASE_URL", "mysql+pymysql://acadeno:acadeno_pw@localhost:3306/acadeno?charset=utf8mb4")
    JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
    JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
    DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"
    ENABLE_SIMULATED_LMS = os.getenv("ENABLE_SIMULATED_LMS", "false").lower() == "true"   # the simulator creates made-up students: off for real use
    INSTITUTE_NAME = os.getenv("INSTITUTE_NAME", "Acadeno").strip() or "Acadeno"
    PRIVACY_CONTACT = os.getenv("PRIVACY_CONTACT", "").strip()          # e-mail or name students can write to about their data
    PRIVACY_VERSION = os.getenv("PRIVACY_VERSION", "2026-12").strip()   # change it when you change the notice: everyone is asked again
    # optional first-admin bootstrap (used only while no admin exists)
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
    ADMIN_NAME = os.getenv("ADMIN_NAME", "Program Admin")
    SETUP_CODE = os.getenv("SETUP_CODE", "").strip()  # if set, the first-time setup screen asks for it
    APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:5173").rstrip("/")
    INVITE_TTL_HOURS = int(os.getenv("INVITE_TTL_HOURS", "72"))
    EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "console")  # console (dev: prints the mail) | smtp
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM = os.getenv("SMTP_FROM", "no-reply@acadeno.local")
    EMAIL_MAX_ATTEMPTS = int(os.getenv("EMAIL_MAX_ATTEMPTS", "3"))
    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")]


settings = Settings()
