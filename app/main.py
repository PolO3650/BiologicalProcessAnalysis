from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from pymongo.errors import PyMongoError
from app.config import get_settings
from app.db import lifespan
from app.deps import get_current_user, require_admin
from app.errors import database_down_error, invalid_request, unexpected_error
from app.etl.etl import SOURCES
from fastapi.middleware.cors import CORSMiddleware
from app.middleware import observability
from app.repository import MongoRepository
from app.routers import admin, analytics, auth, etl, pathways, reactions, molecules, genes, users
from app.schemas import Health

# Dependencies that allow us to codify for each set of routes (router) Who can use each one (it can also be configured at route level).
LOGGED_IN = [Depends(get_current_user)]
ADMIN = [Depends(require_admin)]
# Changed name and description, and added the routes from all the files (data models, etl and analytics).
app = FastAPI(title="BiologicalProcessAnalysis", version="2.0.0", lifespan=lifespan,
    description="Biological processes explorer that also offers different analytical processes to its users.")

app.middleware("http")(observability) # It wraps every request.
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins,
    allow_methods=["*"], allow_headers=["Authorization", "Content-Type"]) # Browsers only let the pages of these origins call the API.
app.include_router(auth.router) # All public except /auth/me, only you can do that.
app.include_router(users.router) # Route-specific dependencies will be used.
app.include_router(admin.router, dependencies=ADMIN) # Routes with admin specific endpoints.

# The exploration and analysis features require users to be logged in, and the etl run functions, admin permissions (normal users shouldn't be able to control the flow of the data).
app.include_router(pathways.router, dependencies=LOGGED_IN)
app.include_router(pathways.categories_router, dependencies=LOGGED_IN)
app.include_router(reactions.router, dependencies=LOGGED_IN)
app.include_router(molecules.router, dependencies=LOGGED_IN)
app.include_router(genes.router, dependencies=LOGGED_IN)
app.include_router(analytics.router, dependencies=LOGGED_IN)
app.include_router(etl.router, dependencies=ADMIN)

app.add_exception_handler(RequestValidationError, invalid_request)
app.add_exception_handler(PyMongoError, database_down_error)
app.add_exception_handler(Exception, unexpected_error)

@app.get("/health", response_model=Health, tags=["meta"])
async def health(request: Request, response: Response):
    """503 if the database is unreachable; "degraded" if the last run of a source failed."""
    try:
        await request.app.state.db.command("ping")
        repo = MongoRepository(request.app.state.db) # We only need to create it once so we remove it from the loop.
        sources = {source: await repo.source_health(source) for source in SOURCES} # Adapted the code to multiple sources, present in SOURCES.
    except PyMongoError:
        response.status_code = 503
        return Health(status="degraded", database="unavailable", sources={})
    failing = any(s.last_run_status == "failed" for s in sources.values())
    return Health(status="degraded" if failing else "ok", database="ok", sources=sources)
