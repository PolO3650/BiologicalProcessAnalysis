from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.repository import AlreadyExists, MongoRepository, NotFound, get_repository
from app.schemas import (Observation, ObservationCreate, ObservationPage, Station,
                         StationCreate, StationPage, StationUpdate)

router = APIRouter(prefix="/stations", tags=["stations"])

Repo = Annotated[MongoRepository, Depends(get_repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def not_found(station_id: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Station '{station_id}' not found")


@router.post("", response_model=Station, status_code=status.HTTP_201_CREATED)
async def create_station(data: StationCreate, repo: Repo, response: Response):
    try:
        station = await repo.create_station(data)
    except AlreadyExists:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Station '{data.station_id}' already exists")
    response.headers["Location"] = f"/stations/{station.station_id}"
    return station


@router.get("", response_model=StationPage)
async def list_stations(repo: Repo, limit: Limit = 20, offset: Offset = 0):
    items, total = await repo.list_stations(limit, offset)
    return StationPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{station_id}", response_model=Station)
async def get_station(station_id: str, repo: Repo):
    try:
        return await repo.get_station(station_id)
    except NotFound:
        raise not_found(station_id)


@router.put("/{station_id}", response_model=Station)
async def replace_station(station_id: str, data: StationUpdate, repo: Repo):
    try:
        return await repo.replace_station(station_id, data)
    except NotFound:
        raise not_found(station_id)


@router.delete("/{station_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_station(station_id: str, repo: Repo):
    try:
        await repo.delete_station(station_id)
    except NotFound:
        raise not_found(station_id)


@router.post("/{station_id}/observations", response_model=Observation,
             status_code=status.HTTP_201_CREATED)
async def add_observation(station_id: str, data: ObservationCreate, repo: Repo):
    try:
        return await repo.add_observation(station_id, data)
    except NotFound:
        raise not_found(station_id)
    except AlreadyExists:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "An observation for that station and time already exists")


@router.get("/{station_id}/observations", response_model=ObservationPage)
async def list_observations(station_id: str, repo: Repo, limit: Limit = 20, offset: Offset = 0):
    try:
        items, total = await repo.list_observations(station_id, limit, offset)
    except NotFound:
        raise not_found(station_id)
    return ObservationPage(items=items, total=total, limit=limit, offset=offset)
