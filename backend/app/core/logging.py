"""Structured JSON logs. Log ids, timings and token counts — never image bytes or extracted text."""

import json
import logging
import sys
from contextvars import ContextVar

analysis_id_var: ContextVar[str | None] = ContextVar("analysis_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        if aid := analysis_id_var.get():
            payload["analysis_id"] = aid
        for key in ("stage", "ms", "tokens", "model", "job_id", "status", "attempt", "code"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("httpx").setLevel("WARNING")


log = logging.getLogger("imagecontext")
