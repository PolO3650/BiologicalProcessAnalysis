from fastapi import FastAPI, Request, Response
from pymongo.errors import PyMongoError

from app.db import lifespan
from app.etl import SOURCE
from app.repository import MongoRepository
from app.routers import analytics, etl, stations
from app.schemas import Health

app = FastAPI(title="WeatherVault", version="2.0.0", lifespan=lifespan,
              description="Weather observations as a service (Distributed Computing hands-on).")
app.include_router(stations.router)
app.include_router(etl.router)
app.include_router(analytics.router)


@app.get("/health", response_model=Health, tags=["meta"])
async def health(request: Request, response: Response):
    """503 if the database is unreachable; "degraded" if the last run of a source failed."""
    try:
        await request.app.state.db.command("ping")
        sources = {SOURCE: await MongoRepository(request.app.state.db).source_health(SOURCE)}
    except PyMongoError:
        response.status_code = 503
        return Health(status="degraded", database="unavailable", sources={})
    failing = any(s.last_run_status == "failed" for s in sources.values())
    return Health(status="degraded" if failing else "ok", database="ok", sources=sources)
