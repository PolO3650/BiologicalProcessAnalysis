from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.repository import MongoRepository, NotFound, get_repository
from app.schemas import DailySummary

router = APIRouter(prefix="/stations", tags=["analytics"])

MAX_RANGE_DAYS = 31


@router.get("/{station_id}/summary/daily", response_model=list[DailySummary])
async def daily_summary(station_id: str, start: date, end: date,
                        repo: Annotated[MongoRepository, Depends(get_repository)]):
    """Minimum, mean and maximum temperature and mean humidity per UTC day (both ends included)."""
    if end < start:
        raise HTTPException(422, "end must not be before start")
    if (end - start).days >= MAX_RANGE_DAYS:
        raise HTTPException(422,
                            f"The range cannot exceed {MAX_RANGE_DAYS} days")
    first = datetime.combine(start, time.min, tzinfo=timezone.utc)
    last = datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc)
    try:
        return await repo.daily_summary(station_id, first, last)
    except NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Station '{station_id}' not found")
