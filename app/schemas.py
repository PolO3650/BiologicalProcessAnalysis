"""Request and response models (the public contract of the API)."""
from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

STATION_ID_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class StationBase(BaseModel):
    name: str = Field(min_length=1, max_length=80, examples=["Lleida - Cappont"])
    latitude: float = Field(ge=-90, le=90, examples=[41.61])
    longitude: float = Field(ge=-180, le=180, examples=[0.62])


class StationCreate(StationBase):
    station_id: str = Field(min_length=3, max_length=30, pattern=STATION_ID_PATTERN,
                            examples=["lleida-01"])


class StationUpdate(StationBase):
    """Full replacement of the mutable fields (PUT). The identifier never changes."""


class Station(StationCreate):
    created_at: AwareDatetime


class StationPage(BaseModel):
    items: list[Station]
    total: int
    limit: int
    offset: int


class ObservationCreate(BaseModel):
    time: AwareDatetime = Field(examples=["2026-11-26T15:00:00Z"])
    temperature_c: float = Field(ge=-90, le=60)
    humidity_pct: float = Field(ge=0, le=100)


class Observation(ObservationCreate):
    station_id: str


class ObservationPage(BaseModel):
    items: list[Observation]
    total: int
    limit: int
    offset: int


class DailySummary(BaseModel):
    day: date
    observations: int
    temperature_min: float
    temperature_avg: float
    temperature_max: float
    humidity_avg: float


RunStatus = Literal["running", "succeeded", "partial", "failed"]


class EtlRun(BaseModel):
    """One execution of an ETL. Stored in the database: it is also the log of the run."""
    run_id: str
    source: str
    status: RunStatus
    past_days: int
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    stations: int = 0
    fetched: int = 0
    inserted: int = 0
    updated: int = 0
    errors: list[str] = []


class EtlRunPage(BaseModel):
    items: list[EtlRun]
    total: int
    limit: int
    offset: int


class SourceHealth(BaseModel):
    last_run_status: RunStatus | None
    last_success: AwareDatetime | None
    last_error: str | None


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    sources: dict[str, SourceHealth]
