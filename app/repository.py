"""Storage layer on MongoDB. Same interface as the in-memory version of session 1."""
import uuid
from datetime import datetime, timezone

from fastapi import Request
from pymongo import ReturnDocument, UpdateOne
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.schemas import (DailySummary, EtlRun, Observation, ObservationCreate, SourceHealth,
                         Station, StationCreate, StationUpdate)

NO_ID = {"_id": 0}      # MongoDB's internal identifier is not part of our contract


class AlreadyExists(Exception):
    pass


class NotFound(Exception):
    pass


class MongoRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.stations = db.stations
        self.observations = db.observations
        self.runs = db.etl_runs

    # ----- stations
    async def create_station(self, data: StationCreate) -> Station:
        station = Station(**data.model_dump(), created_at=datetime.now(timezone.utc))
        try:
            await self.stations.insert_one(station.model_dump())
        except DuplicateKeyError:
            raise AlreadyExists(data.station_id) from None
        return station

    async def list_stations(self, limit: int, offset: int) -> tuple[list[Station], int]:
        cursor = self.stations.find({}, NO_ID).sort("station_id").skip(offset).limit(limit)
        items = [Station(**doc) async for doc in cursor]
        return items, await self.stations.count_documents({})

    async def all_stations(self) -> list[Station]:
        return [Station(**doc) async for doc in self.stations.find({}, NO_ID).sort("station_id")]

    async def get_station(self, station_id: str) -> Station:
        doc = await self.stations.find_one({"station_id": station_id}, NO_ID)
        if doc is None:
            raise NotFound(station_id)
        return Station(**doc)

    async def replace_station(self, station_id: str, data: StationUpdate) -> Station:
        doc = await self.stations.find_one_and_update(
            {"station_id": station_id}, {"$set": data.model_dump()},
            projection=NO_ID, return_document=ReturnDocument.AFTER)
        if doc is None:
            raise NotFound(station_id)
        return Station(**doc)

    async def delete_station(self, station_id: str) -> None:
        result = await self.stations.delete_one({"station_id": station_id})
        if result.deleted_count == 0:
            raise NotFound(station_id)
        await self.observations.delete_many({"station_id": station_id})

    # ----- observations
    async def add_observation(self, station_id: str, data: ObservationCreate) -> Observation:
        await self.get_station(station_id)
        observation = Observation(station_id=station_id, **data.model_dump())
        try:
            await self.observations.insert_one(observation.model_dump())
        except DuplicateKeyError:
            raise AlreadyExists(station_id) from None
        return observation

    async def list_observations(self, station_id: str, limit: int,
                                offset: int) -> tuple[list[Observation], int]:
        await self.get_station(station_id)
        query = {"station_id": station_id}
        cursor = self.observations.find(query, NO_ID).sort("time", -1).skip(offset).limit(limit)
        items = [Observation(**doc) async for doc in cursor]
        return items, await self.observations.count_documents(query)

    async def upsert_observations(self, station_id: str, rows: list[dict]) -> dict:
        """Idempotent write: running it twice with the same rows changes nothing."""
        if not rows:
            return {"inserted": 0, "updated": 0}
        operations = [
            UpdateOne({"station_id": station_id, "time": row["time"]},
                      {"$set": {"temperature_c": row["temperature_c"],
                                "humidity_pct": row["humidity_pct"]}},
                      upsert=True)
            for row in rows]
        result = await self.observations.bulk_write(operations, ordered=False)
        return {"inserted": result.upserted_count, "updated": result.modified_count}

    async def daily_summary(self, station_id: str, start: datetime,
                            end: datetime) -> list[DailySummary]:
        await self.get_station(station_id)
        pipeline = [
            {"$match": {"station_id": station_id, "time": {"$gte": start, "$lt": end}}},
            {"$group": {
                "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$time"}},
                "observations": {"$sum": 1},
                "temperature_min": {"$min": "$temperature_c"},
                "temperature_avg": {"$avg": "$temperature_c"},
                "temperature_max": {"$max": "$temperature_c"},
                "humidity_avg": {"$avg": "$humidity_pct"}}},
            {"$sort": {"_id": 1}},
        ]
        cursor = await self.observations.aggregate(pipeline)
        return [DailySummary(day=doc.pop("_id"), **doc) async for doc in cursor]

    # ----- ETL runs
    async def create_run(self, source: str, past_days: int) -> EtlRun:
        run = EtlRun(run_id=uuid.uuid4().hex, source=source, status="running",
                     past_days=past_days, started_at=datetime.now(timezone.utc))
        await self.runs.insert_one(run.model_dump())
        return run

    async def finish_run(self, run_id: str, status: str, errors: list[str], **counts) -> None:
        await self.runs.update_one({"run_id": run_id}, {"$set": {
            "status": status, "errors": errors, "finished_at": datetime.now(timezone.utc),
            **counts}})

    async def get_run(self, source: str, run_id: str) -> EtlRun:
        doc = await self.runs.find_one({"source": source, "run_id": run_id}, NO_ID)
        if doc is None:
            raise NotFound(run_id)
        return EtlRun(**doc)

    async def list_runs(self, source: str, limit: int, offset: int) -> tuple[list[EtlRun], int]:
        query = {"source": source}
        cursor = self.runs.find(query, NO_ID).sort("started_at", -1).skip(offset).limit(limit)
        items = [EtlRun(**doc) async for doc in cursor]
        return items, await self.runs.count_documents(query)

    async def source_health(self, source: str) -> SourceHealth:
        newest_first = [("started_at", -1)]
        last = await self.runs.find_one({"source": source, "status": {"$ne": "running"}},
                                        NO_ID, sort=newest_first)
        success = await self.runs.find_one({"source": source, "status": "succeeded"},
                                           NO_ID, sort=newest_first)
        return SourceHealth(
            last_run_status=last["status"] if last else None,
            last_success=success["finished_at"] if success else None,
            last_error=last["errors"][0] if last and last["errors"] else None)


def get_repository(request: Request) -> MongoRepository:
    """FastAPI dependency: a repository bound to the database opened at start-up."""
    return MongoRepository(request.app.state.db)
