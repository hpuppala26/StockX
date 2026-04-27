"""
StockPulse — Configuration
Loads settings from .env file or environment variables.
"""

import os
from pathlib import Path

# Load .env file if it exists
_env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    with open(_env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())

# ── API Keys ──
FINNHUB_API_KEY = os.environ.get("FINNHUB_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# ── Robinhood (legacy — now per-user via DB) ──
ROBINHOOD_EMAIL = os.environ.get("ROBINHOOD_EMAIL", "")
ROBINHOOD_PASSWORD = os.environ.get("ROBINHOOD_PASSWORD", "")

# ── Cache ──
CACHE_TTL_SECONDS = int(os.environ.get("CACHE_TTL_SECONDS", "30"))

# ── App ──
PORT = int(os.environ.get("PORT", "5001"))
DEBUG = os.environ.get("DEBUG", "true").lower() == "true"

# ── Auth & Security ──
SECRET_KEY = os.environ.get("SECRET_KEY", "stockpulse-dev-secret-change-in-production-2026")

# ── AI Settings ──
AI_FREE_DAILY_LIMIT = int(os.environ.get("AI_FREE_DAILY_LIMIT", "3"))
AI_MODEL = os.environ.get("AI_MODEL", "gemini-2.5-flash")

# ── Database ──
DATABASE_URL = os.environ.get("DATABASE_URL")

# ── SMTP (Email OTP) ──
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_EMAIL = os.environ.get("SMTP_EMAIL", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
