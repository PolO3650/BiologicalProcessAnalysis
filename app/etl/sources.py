"""Calling the external sources defensively: timeouts, retries with backoff, and a pause between calls."""
from asyncio import sleep
from logging import getLogger
from httpx import AsyncClient, TransportError, Response
from app.config import Settings

# Name changed to a suitable one for the practice.
logger = getLogger("bioprocesses.sources")
RETRYABLE_STATUS = {429, 500, 502, 503, 504}

# Adapted to make it general.
class SourceUnavailable(Exception):
    """A source could not be reached after all the attempts."""

# Generic method in charge of extracting information from the given source
async def fetch(http: AsyncClient, settings: Settings, url: str, pause_s: float, method: str = "GET", 
    params: dict | None = None, json: dict | None = None, headers: dict | None = None, follow_redirects: bool = False) -> Response:
    """Calls a URL with a timeout, retrying failures at most attempt times with a growing delay. 
    Returns the response and raises for errors that can't be fixed (404, all attempts failed, ..), and waits between requests to not overwhelm the sources."""
    # Parameter changes: params are here for the query parameters, flexible as each source needs their own, url for the source flexibility, follow redirects to avoid problems with uniprot, pause_s for different request rates (ensembl has different needs), 
    # Also, headers for ensembl to answer in JSON format, and method and json for the paralogue genes: instead of asking for them one by one, there is a post version that with a json input with the data replies once with everything (more efficient).
    delay = settings.source_backoff_s
    reason = "no attempt made"
    attempts = settings.source_max_attempts
    try:
        for attempt in range(1, attempts + 1):
            wait = delay
            try:
                # Generic call to allow both get and post calls (ensembl needs it).
                response = await http.request(method, url, params=params, json=json, headers=headers,
                    follow_redirects=follow_redirects, timeout=settings.source_timeout_s)
                if response.status_code not in RETRYABLE_STATUS:
                    response.raise_for_status()
                    return response
                reason = f"HTTP {response.status_code}"
                # Ensembl is documented to provide a retry after value to use instead of the delay, and it seems that the other APIs can do so too, so we use that if given.
                retry_after = response.headers.get("Retry-After")
                if retry_after is not None:
                    wait = float(retry_after)
            except TransportError as error:
                reason = type(error).__name__
            logger.warning("source call failed: attempt %d/%d, %s (%s)", attempt, attempts, reason, url)
            if attempt < attempts:
                # We use delay by default except for ensembl.
                await sleep(wait) 
                delay *= 2
        raise SourceUnavailable(reason)
    # Added so no matter what, even in success, the process sleeps to not overwhelm the APIs.
    finally:
        await sleep(pause_s)