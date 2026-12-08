"""[P2-DB-01] Idempotent SQL migration runner for SDIFE."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import create_engine, text

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analytics_engine.config import DATABASE_URL

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def run_migrations() -> list[str]:
    """Apply any unapplied .sql files in database/migrations/ in sorted order."""
    engine = create_engine(DATABASE_URL)
    applied_now: list[str] = []

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        already = set(
            conn.execute(text("SELECT version FROM schema_migrations")).scalars().all()
        )

    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    for sql_file in files:
        version = sql_file.name
        if version in already:
            print(f"Skipping already-applied migration: {version}")
            continue
        sql_text = sql_file.read_text(encoding="utf-8")
        with engine.begin() as conn:
            conn.exec_driver_sql(sql_text)
            conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES (:v)"),
                {"v": version},
            )
        print(f"Applied migration: {version}")
        applied_now.append(version)

    if not applied_now:
        print("No new migrations to apply.")
    return applied_now


if __name__ == "__main__":
    run_migrations()
