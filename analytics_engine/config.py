"""[CF-01] Configuration & environment constants for SDIFE analytics engine."""

from __future__ import annotations

import os
from pathlib import Path


def _load_dotenv() -> None:
    """Load key=value pairs from repo-root .env into os.environ if not already set."""
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_load_dotenv()


def _env_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _env_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://sdife:sdife_password@db:5432/sdife",
)
SEED: int = _env_int("SEED", 42)
CURRENCY_CODE: str = os.getenv("CURRENCY_CODE", "USD")

HISTORY_DAYS: int = _env_int("HISTORY_DAYS", 365)
STATS_WINDOW_DAYS: int = _env_int("STATS_WINDOW_DAYS", 90)
FORECAST_HORIZON_DAYS: int = _env_int("FORECAST_HORIZON_DAYS", 60)
HOLDOUT_DAYS: int = _env_int("HOLDOUT_DAYS", 14)
REVIEW_CYCLE_DAYS: int = _env_int("REVIEW_CYCLE_DAYS", 14)
SEASONAL_PERIODS: int = _env_int("SEASONAL_PERIODS", 7)
MIN_HISTORY_DAYS: int = _env_int("MIN_HISTORY_DAYS", 56)
SPARSE_MIN_NONZERO_DAYS: int = _env_int("SPARSE_MIN_NONZERO_DAYS", 28)
CROSTON_ALPHA: float = _env_float("CROSTON_ALPHA", 0.1)
CI_Z_80: float = _env_float("CI_Z_80", 1.2816)
IQR_MULTIPLIER: float = _env_float("IQR_MULTIPLIER", 1.5)
ABC_A_CUTOFF: float = _env_float("ABC_A_CUTOFF", 0.80)
ABC_B_CUTOFF: float = _env_float("ABC_B_CUTOFF", 0.95)
XYZ_X_MAX: float = _env_float("XYZ_X_MAX", 0.5)
XYZ_Y_MAX: float = _env_float("XYZ_Y_MAX", 1.0)
CLASS_Z: dict[str, float] = {"A": 1.96, "B": 1.65, "C": 1.28}

_skip_raw = os.getenv("SEASONAL_SKIP_CAP_SKUS", "")
SEASONAL_SKIP_CAP_SKUS: set[str] = {
    s.strip() for s in _skip_raw.split(",") if s.strip()
}

# [P2-CF-01] Phase 2 feature flags & constants
ENABLE_CENSORED_CORRECTION: bool = _env_bool("ENABLE_CENSORED_CORRECTION", True)
ENABLE_LT_VARIABILITY: bool = _env_bool("ENABLE_LT_VARIABILITY", True)
ENABLE_PO_TABLE: bool = _env_bool("ENABLE_PO_TABLE", True)
ORDER_POLICY: str = os.getenv("ORDER_POLICY", "EOQ").strip().upper()

CENSOR_REF_WINDOW_DAYS: int = _env_int("CENSOR_REF_WINDOW_DAYS", 56)
CENSOR_MIN_WEEKDAY_OBS: int = _env_int("CENSOR_MIN_WEEKDAY_OBS", 3)
CENSOR_MIN_ANY_OBS: int = _env_int("CENSOR_MIN_ANY_OBS", 7)
CENSOR_LONG_RUN_DAYS: int = _env_int("CENSOR_LONG_RUN_DAYS", 14)
CENSOR_LOW_CONF_PCT: float = _env_float("CENSOR_LOW_CONF_PCT", 40.0)
PROMO_UPLIFT_MIN_OBS: int = _env_int("PROMO_UPLIFT_MIN_OBS", 3)
LT_MAX_OBS: int = _env_int("LT_MAX_OBS", 12)
LT_SHRINK_K: int = _env_int("LT_SHRINK_K", 4)
LT_CV_PRIOR: float = _env_float("LT_CV_PRIOR", 0.15)
MAX_COVER_DAYS: int = _env_int("MAX_COVER_DAYS", 60)
DEFAULT_ORDERING_COST: float = _env_float("DEFAULT_ORDERING_COST", 25.0)
DEFAULT_HOLDING_RATE: float = _env_float("DEFAULT_HOLDING_RATE", 0.20)

# [P4-CF-01] Phase 4 Auth & RBAC config
ENABLE_AUTH: bool = _env_bool("ENABLE_AUTH", False)
JWT_SECRET: str = os.getenv("JWT_SECRET", "change-me-in-production-sdife")
JWT_EXPIRE_MINUTES: int = _env_int("JWT_EXPIRE_MINUTES", 480)

# [P5-CF-01] Phase 5 Observability & Rate Limiting
LOG_FORMAT: str = os.getenv("LOG_FORMAT", "text").strip().lower()
RATE_LIMIT_RPM: int = _env_int("RATE_LIMIT_RPM", 0)
