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
