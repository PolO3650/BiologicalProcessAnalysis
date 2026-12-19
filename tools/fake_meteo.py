"""A local stand-in for the Open-Meteo forecast API, for offline work and failure injection.

    uvicorn tools.fake_meteo:app --port 9000
    FAIL_RATE=0.5 uvicorn tools.fake_meteo:app --port 9000     # half of the calls fail
    DELAY_S=8 uvicorn tools.fake_meteo:app --port 9000         # every call is slow

Point the service at it with METEO_URL=http://localhost:9000/v1/forecast
"""
import asyncio
import logging
import math
import os
import random
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query

FAIL_RATE = float(os.getenv("FAIL_RATE", "0"))
DELAY_S = float(os.getenv("DELAY_S", "0"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("fake_meteo")
app = FastAPI(title="Fake Open-Meteo")


@app.get("/v1/forecast")
async def forecast(latitude: Annotated[float, Query(ge=-90, le=90)],
                   longitude: Annotated[float, Query(ge=-180, le=180)],
                   past_days: Annotated[int, Query(ge=0, le=92)] = 0,
                   forecast_days: Annotated[int, Query(ge=0, le=16)] = 7):
    await asyncio.sleep(DELAY_S)
    if random.random() < FAIL_RATE:
        logger.error("simulated outage for (%s, %s)", latitude, longitude)
        raise HTTPException(503, "Simulated outage")
    logger.info("forecast served for (%s, %s)", latitude, longitude)
    midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = midnight - timedelta(days=past_days)
    hours = [start + timedelta(hours=h) for h in range(24 * (past_days + forecast_days))]
    base = 25 - abs(latitude) / 3                     # colder away from the equator
    return {
        "latitude": latitude, "longitude": longitude, "timezone": "GMT",
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C",
                         "relative_humidity_2m": "%"},
        "hourly": {
            "time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
            "temperature_2m": [round(base + 5 * math.sin((h.hour - 9) / 24 * 2 * math.pi), 1)
                               for h in hours],
            "relative_humidity_2m": [round(60 - 20 * math.sin((h.hour - 9) / 24 * 2 * math.pi))
                                     for h in hours],
        },
    }
