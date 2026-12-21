"""ETL for the Open-Meteo forecast API: extract, transform, load.

Every remote call has a timeout. Transient failures are retried with exponential
backoff; errors that a retry cannot fix are raised at once.
"""
import asyncio
import logging
from datetime import datetime, timezone

import httpx

from app.config import Settings
from app.repository import MongoRepository

logger = logging.getLogger("weathervault.etl")

SOURCE = "open-meteo"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class MeteoUnavailable(Exception):
    """The weather service could not be reached after all the attempts."""


async def fetch_hourly(http: httpx.AsyncClient, settings: Settings, latitude: float,
                       longitude: float, past_days: int) -> dict:
    params = {"latitude": latitude, "longitude": longitude,
              "hourly": "temperature_2m,relative_humidity_2m",
              "past_days": past_days, "forecast_days": 1, "timezone": "GMT"}
    delay = settings.meteo_backoff_s
    reason = "no attempt made"
    for attempt in range(1, settings.meteo_max_attempts + 1):
        try:
            response = await http.get(settings.meteo_url, params=params,
                                      timeout=settings.meteo_timeout_s)
            if response.status_code not in RETRYABLE_STATUS:
                response.raise_for_status()        # other 4xx: our request is wrong
                return response.json()
            reason = f"HTTP {response.status_code}"
        except httpx.TransportError as error:       # timeouts and connection errors
            reason = type(error).__name__
        logger.warning("weather service call failed (attempt %d of %d): %s",
                       attempt, settings.meteo_max_attempts, reason)
        if attempt < settings.meteo_max_attempts:
            await asyncio.sleep(delay)
            delay *= 2
    raise MeteoUnavailable(reason)


def to_observations(payload: dict) -> list[dict]:
    """Keep past hours with complete data, as timezone-aware UTC datetimes."""
    hourly = payload["hourly"]
    now = datetime.now(timezone.utc)
    rows = []
    for time, temperature, humidity in zip(hourly["time"], hourly["temperature_2m"],
                                           hourly["relative_humidity_2m"]):
        moment = datetime.fromisoformat(time).replace(tzinfo=timezone.utc)
        if temperature is None or humidity is None or moment > now:
            continue
        rows.append({"time": moment, "temperature_c": temperature, "humidity_pct": humidity})
    return rows


async def run_etl(run_id: str, repo: MongoRepository, http: httpx.AsyncClient,
                  settings: Settings, past_days: int) -> None:
    """One run over every station. Runs in the background and never raises:
    whatever happens, the run ends with a final status in the database."""
    logger.info("ETL run %s started", run_id)
    counts = {"stations": 0, "fetched": 0, "inserted": 0, "updated": 0}
    errors: list[str] = []
    try:
        for station in await repo.all_stations():
            counts["stations"] += 1
            try:
                payload = await fetch_hourly(http, settings, station.latitude,
                                             station.longitude, past_days)
            except MeteoUnavailable as error:
                errors.append(f"{station.station_id}: unavailable ({error})")
                continue
            except httpx.HTTPStatusError as error:
                errors.append(f"{station.station_id}: rejected "
                              f"(HTTP {error.response.status_code})")
                continue
            rows = to_observations(payload)
            stored = await repo.upsert_observations(station.station_id, rows)
            counts["fetched"] += len(rows)
            counts["inserted"] += stored["inserted"]
            counts["updated"] += stored["updated"]
        if not errors:
            status = "succeeded"
        elif len(errors) < counts["stations"]:
            status = "partial"
        else:
            status = "failed"
    except Exception as error:                       # for example, the database went away
        logger.exception("ETL run %s crashed", run_id)
        errors.append(f"unexpected error: {type(error).__name__}")
        status = "failed"
    await repo.finish_run(run_id, status, errors, **counts)
    logger.info("ETL run %s finished: %s, %s, %d errors", run_id, status, counts, len(errors))
