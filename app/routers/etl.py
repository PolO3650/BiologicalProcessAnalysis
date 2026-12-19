from typing import Annotated

import httpx
from fastapi import (APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request,
                     Response, status)

from app.config import Settings, get_settings
from app.etl import SOURCE, run_etl
from app.repository import MongoRepository, NotFound, get_repository
from app.schemas import EtlRun, EtlRunPage

router = APIRouter(prefix="/etl", tags=["etl"])

SOURCES = {SOURCE}


def known_source(source: str) -> str:
    """Dependency on the path parameter: an unknown source is a resource that does not exist."""
    if source not in SOURCES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown source '{source}'")
    return source


def get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http


Source = Annotated[str, Depends(known_source)]
Repo = Annotated[MongoRepository, Depends(get_repository)]


@router.post("/{source}/run", response_model=EtlRun, status_code=status.HTTP_202_ACCEPTED)
async def start_run(source: Source, repo: Repo, background: BackgroundTasks, response: Response,
                    http: Annotated[httpx.AsyncClient, Depends(get_http)],
                    settings: Annotated[Settings, Depends(get_settings)],
                    past_days: Annotated[int, Query(ge=0, le=7)] = 1):
    """Start a run and answer at once. The run continues after the response is sent."""
    run = await repo.create_run(source, past_days)
    background.add_task(run_etl, run.run_id, repo, http, settings, past_days)
    response.headers["Location"] = f"/etl/{source}/runs/{run.run_id}"
    return run


@router.get("/{source}/runs/{run_id}", response_model=EtlRun)
async def get_run(source: Source, run_id: str, repo: Repo):
    try:
        return await repo.get_run(source, run_id)
    except NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Run '{run_id}' not found")


@router.get("/{source}/results", response_model=EtlRun)
async def last_result(source: Source, repo: Repo):
    """The most recent run of the source."""
    items, _ = await repo.list_runs(source, limit=1, offset=0)
    if not items:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No runs yet for '{source}'")
    return items[0]


@router.get("/{source}/history", response_model=EtlRunPage)
async def history(source: Source, repo: Repo,
                  limit: Annotated[int, Query(ge=1, le=100)] = 20,
                  offset: Annotated[int, Query(ge=0)] = 0):
    items, total = await repo.list_runs(source, limit, offset)
    return EtlRunPage(items=items, total=total, limit=limit, offset=offset)
