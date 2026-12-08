# Assumptions & Implementation Notes

This file records minimal, reasonable choices made where `project_blueprint_sdife_phase1.md` is silent.

## Environment & Tooling
- **Local Python version:** Host machine has Python 3.10.6; Docker images will use `python:3.11-slim` as specified in §2.
- **Local `.env` vs `.env.example`:** `.env.example` uses `POSTGRES_HOST=db` for Docker Compose networking (§5). Local `.env` (gitignored) sets `POSTGRES_HOST=localhost` so host-side CLI commands (`seed.py`, `run_pipeline.py`, `uvicorn`) connect to the exposed Docker `db` port `5432`.

## Database & Seed (`database/seed.py`)
- **Last sale date:** `yesterday` relative to `datetime.date.today()` when `seed.py` is run, with 365 days of history (`[yesterday - 364, yesterday]`).
- **On-order quantities:** Exactly 3 SKUs receive `on_order_qty > 0` (e.g., 15–50% of their 14-day demand) to exercise `inventory_position = current_stock + on_order_qty`.
- **Self-check segmentation:** `seed.py` computes 90-day raw revenue and 90-day daily quantities (including 0-sale days) up to `yesterday` and calls `analytics_engine.segmentation` to verify all 9 ABC-XYZ cells have `>= 1` SKU.
