from typing import Annotated
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from app.config import Settings, get_settings
from app.etl.etl import SOURCES, run_etl
from httpx import AsyncClient
from app.repository import NotFound
from app.routers.common import Limit, Offset, Repo, not_found
from app.schemas import EtlRun, EtlRunPage

router = APIRouter(prefix="/etl", tags=["etl"])

def known_source(source: str) -> str:
    """Dependency on the path parameter: an unknown source is a resource that does not exist."""
    if source not in SOURCES: # SOURCES is now a dictionary with the sources (api), related functions and dependencies. 
        raise not_found(f"Source '{source}'") # Uses custom exception function from common.py.
    return source

def get_http(request: Request) -> AsyncClient:
    return request.app.state.http

Source = Annotated[str, Depends(known_source)]

@router.post("/{source}/run", response_model=EtlRun, status_code=status.HTTP_202_ACCEPTED)
async def start_run(source: Source, repo: Repo, background: BackgroundTasks, response: Response, http: 
    Annotated[AsyncClient, Depends(get_http)],settings: Annotated[Settings, Depends(get_settings)], force: bool = False):
    """Start a run and answer at once. The run continues after the response is sent. Force ignores the version check and makes a run happen regardless"""
    run = await repo.create_run(source, force) # Swapped past_days for force to be able to force data fetching in the admin interface.
    background.add_task(run_etl, source, run.run_id, repo, http, settings, force) # Swapped past_days for force to be able to force data fetching in the admin interface, and added source. 
    response.headers["Location"] = f"/etl/{source}/runs/{run.run_id}"
    return run

@router.get("/{source}/runs/{run_id}", response_model=EtlRun)
async def get_run(source: Source, run_id: str, repo: Repo):
    """Returns the data of a specific run from its id."""
    try:
        return await repo.get_run(source, run_id)
    except NotFound:
        raise not_found(f"Run '{run_id}'") # Uses custom exception function from common.py.

@router.get("/{source}/results", response_model=EtlRun)
async def last_result(source: Source, repo: Repo):
    """Returns the most recent run of the source."""
    items, _ = await repo.list_runs(source, limit=1, offset=0)
    if not items:
        raise not_found(f"Runs of '{source}'") # Uses custom exception function from common.py.
    return items[0]

@router.get("/{source}/history", response_model=EtlRunPage)
async def history(source: Source, repo: Repo, limit: Limit = 20, offset: Offset = 0):
    """Returns a paginated list of the source runs sorted by date (most recent first)."""
    items, total = await repo.list_runs(source, limit, offset)
    return EtlRunPage(items=items, total=total, limit=limit, offset=offset)