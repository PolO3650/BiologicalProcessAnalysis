"""Structured (JSON) logging with request and correlation identifiers. One JSON object per line on standard output: easy to grep, easy to ship to a log platform."""
import json
from logging import getLogger,WARNING, LogRecord, Formatter, StreamHandler
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

# A variable with a different value for each request.
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")

# The fields every log message already has by default.
_STANDARD_FIELDS = set(LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime", "taskName"}

# Converts each message into a JSON object.
class JsonFormatter(Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            "correlation_id": correlation_id_var.get()}
        # Anything passed with logger.info(..., extra={...}) becomes a field of its own.
        entry.update({k: v for k, v in record.__dict__.items() if k not in _STANDARD_FIELDS})
        if record.exc_info: # If it's an error, it adds the whole trace.
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)

# Applies that format to every logger, and also the uvicorn server ones.
def configure_logging(service: str, level: str = "INFO") -> None:
    handler = StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    root = getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error"):
        getLogger(name).handlers = []
        getLogger(name).propagate = True
    getLogger("uvicorn.access").disabled = True
    getLogger("httpx").setLevel(WARNING)