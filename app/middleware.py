"""One middleware gives every request an identity, an access-log line and a usage record."""
from logging import getLogger 
from re import compile
import time
from uuid import uuid4
from datetime import datetime, timezone
from fastapi import Request
from app.logging_config import correlation_id_var, request_id_var

logger = getLogger("bioprocesses.access")
SAFE_ID = compile(r"^[A-Za-z0-9._-]{1,64}$") # never trust a header blindly.
async def observability(request: Request, call_next):
    # ---------- BEFORE ----------
    # Gives the requests a number, and saves the incoming id if if matches the safe pattern.
    request_id = uuid4().hex
    incoming = request.headers.get("x-correlation-id", "")
    correlation_id = incoming if SAFE_ID.match(incoming) else request_id
    # Leaves them in a place where the logs can find them and starts the stopwatch.
    request_id_var.set(request_id)
    correlation_id_var.set(correlation_id)
    started = time.perf_counter()
    status_code = 500 # If the endpoint crashes, this is the status code that stays.
    try:
        response = await call_next(request) # Endpoint call.
        # It went well, so we store the code and store the ids to the response.
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id
        return response
    except Exception:
        # An error happened and we log accordingly.
        logger.exception("unhandled error")
        raise
    finally:
        # Puts the record data regardless, what they asked for, how it went, duration and who asked for it (method and path, status, duration_ms and username).
        route = request.scope.get("route")
        event = {"method": request.method,
            "route": route.path if route else "unmatched","status": status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "username": getattr(request.state, "username", None)}
        # Prints the info in the terminal and saves it in mongo for statistics (passing the event dictionary as named parameters) (it also handles failures).
        logger.info("request completed", extra=event)
        try:
            await request.app.state.db.usage.insert_one({**event, "time": datetime.now(timezone.utc),
                "request_id": request_id, "correlation_id": correlation_id})
        except Exception:
            logger.warning("could not record usage event", exc_info=True)