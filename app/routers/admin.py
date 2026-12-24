"""API endpoints with the usage statistics of the platform, only for administrators."""
from datetime import datetime, timedelta, timezone
from typing import Annotated
from fastapi import APIRouter, Query, Request
from app.schemas import RouteUsage, UserUsage

router = APIRouter(prefix="/admin", tags=["admin"])
Hours = Annotated[int, Query(ge=1, le=720, description="How many hours back to look")] # Hour type defined by both endpoints.

# Shared calculations for both endpoints: number of registers, client errors (4xx) and server errors (5xx), for each method and route from the usage data.
COUNTS = {
    "requests": {"$sum": 1},
    "client_errors": {"$sum": {"$cond": [{"$and": [{"$gte": ["$status", 400]}, {"$lt": ["$status", 500]}]}, 1, 0]}},
    "server_errors": {"$sum": {"$cond": [{"$gte": ["$status", 500]}, 1, 0]}}}

# Auxiliary function in both endpoints that fetches only the records of the last hours (time >= now - hours, the parameter).
def since(hours: int) -> dict:
    return {"$match": {"time": {"$gte": datetime.now(timezone.utc) - timedelta(hours=hours)}}}

# Calculates the different amount of errors, the total of requests, average and max time for each pair of method and route (returns a list (sorted from most to least requests) with the data converted in database models).
@router.get("/usage/routes", response_model=list[RouteUsage])
async def usage_by_route(request: Request, hours: Hours = 24):
    """Obtains the requests done by users in the last specified horus (query parameter), calculates stats for each route and method pair and puts them in a list before returning it."""
    pipeline = [since(hours), # Defines the processing pipepline that obtains the recent (now-hours, now) requests, groups the ones with the same method and route, and then counts the amount of registers per method and route pair and also the client (between 400 and 500) and server (greater than 500) errors.
        {"$group": {"_id": {"method": "$method", "route": "$route"}, **COUNTS,
            "avg_ms": {"$avg": "$duration_ms"}, "max_ms": {"$max": "$duration_ms"}}}, # The pipeline also calculates the average of the duration in milliseconds and the maximum value for each key, and finally sorts the results by the number of counts (request) from greater to lower.
        {"$sort": {"requests": -1}}]
    # Applies the pipleline on the usage data in the database (user requests) and build the list of database models for each one, removing the compound id from the document to flatten it and add its individual fields separately.
    cursor = await request.app.state.db.usage.aggregate(pipeline)
    return [RouteUsage(**doc.pop("_id"), **doc) async for doc in cursor] 

# Calculates the different amount of errors, the total of requests, and last request for each user (returns a list (sorted from most to least requests) with the data converted in database models).
@router.get("/usage/users", response_model=list[UserUsage])
async def usage_by_user(request: Request, hours: Hours = 24):
    """Obttains the requests done by users in the last specified hours (query paramter), calculate stats for reach user and puts them in a list before returning it (the most active user,the one with more requests, goes first."""
    pipeline = [since(hours), # Defines the processing pipepline that obtains the recent (now-hours, now) requests, groups the ones with the same user, and then counts the amount of registers, errors per user client (between 400 and 500) and server (greater than 500) errors.
        {"$group": {"_id": "$username", **COUNTS, "last_seen": {"$max": "$time"}}},
        {"$sort": {"requests": -1}}]
    # Applies the pipleline on the usage data in the database (user requests) and build the list of database models for each one, removing the compound id from the document to flatten it and add its individual fields separately.
    cursor = await request.app.state.db.usage.aggregate(pipeline)
    return [UserUsage(username=doc.pop("_id"), **doc) async for doc in cursor]