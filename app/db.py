"""Application lifespan: one MongoDB client and one HTTP client for the whole process."""
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from pymongo import AsyncMongoClient

from app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(level=settings.log_level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    mongo = AsyncMongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    db = mongo[settings.mongodb_db]
    # Unique indexes turn "no duplicates" from a hope into a guarantee.
    await db.stations.create_index("station_id", unique=True)
    await db.observations.create_index([("station_id", 1), ("time", -1)], unique=True)
    await db.etl_runs.create_index("run_id", unique=True)
    await db.etl_runs.create_index([("source", 1), ("started_at", -1)])
    app.state.db = db
    app.state.http = httpx.AsyncClient()
    yield
    await app.state.http.aclose()
    await mongo.close()
