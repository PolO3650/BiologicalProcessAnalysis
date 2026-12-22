from fastapi import FastAPI, Request, Response
from pymongo.errors import PyMongoError
from app.db import lifespan
from app.etl import SOURCE
from app.repository import MongoRepository
from app.routers import analytics, etl, pathways, reactions, molecules, genes
from app.schemas import Health

# Changed name and description, and added the routes from all the files (data models, etl and analytics).
app = FastAPI(title="BiologicalProcessAnalysis", version="2.0.0", lifespan=lifespan,
              description="Biological processes explorer that also offers different analytical processes to its users.")
app.include_router(pathways.router)
app.include_router(pathways.categories_router)
app.include_router(reactions.router)
app.include_router(molecules.router)
app.include_router(genes.router)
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
