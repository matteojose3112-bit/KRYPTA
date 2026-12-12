import json
import logging
from datetime import datetime, timezone


class JsonLogFormatter(logging.Formatter):
    """Emit structured logs without serializing arbitrary LogRecord fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in ("event", "request_id", "method", "route", "status_code", "duration_ms", "job_id"):
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging() -> None:
    """Install one JSON stream handler while preserving test/host handlers."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(getattr(handler, "_krypta_json", False) for handler in root.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        handler._krypta_json = True
        root.addHandler(handler)
