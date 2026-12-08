"""[P5-OBS-01] Structured JSON logging configuration."""

from __future__ import annotations

import datetime as dt
import json
import logging

from analytics_engine import config as ae_config


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload.update(extra_fields)
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=logging.INFO)
    if ae_config.LOG_FORMAT == "json":
        fmt = JsonLogFormatter()
        for handler in root.handlers:
            handler.setFormatter(fmt)
