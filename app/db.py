"""Application lifespan: one MongoDB client and one HTTP client for the whole process."""
from asyncio import create_task
from contextlib import asynccontextmanager
from httpx import AsyncClient
from fastapi import FastAPI
from pymongo import AsyncMongoClient
from app.config import get_settings, get_catalog
from app.etl.etl import schedule_runs
from app.logging_config import configure_logging
from app.repository import AlreadyExists, MongoRepository
from app.security import hash_password

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    get_catalog() # Catches mistakes in the catalog early.
    configure_logging("bioprocesses", settings.log_level)
    mongo = AsyncMongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    db = mongo[settings.mongodb_db]

    # Pathway indexes: unique id index, indexes to speed up the sorting by category and name and the filter by category parts in the repository functions.
    await db.pathways.create_index("st_id", unique=True)
    await db.pathways.create_index([("category", 1), ("name", 1)])

    # Reaction indexes: unique id index, indexes to speed up the sorting by name and the filter by elements inside the pathway and participants lists.
    await db.reactions.create_index("st_id", unique=True)
    await db.reactions.create_index("pathway_ids")
    await db.reactions.create_index("participants")
    await db.reactions.create_index("name")

    # Molecule indexes: unique id index, indexes to speed up the sorting by name, and optimize the pagination method with both filters and sorting procedures.
    await db.molecules.create_index("mol_id", unique=True)
    await db.molecules.create_index("name")
    await db.molecules.create_index([("kind", 1), ("name", 1)])

    # Genes indexes: unique id index, indexes to speed up the sorting by symbol and the filter by specific chromosomes (also the run ones at the end).
    await db.genes.create_index("gene_id", unique=True)
    await db.genes.create_index("symbol")
    await db.genes.create_index("chromosome")
    await db.etl_runs.create_index("run_id", unique=True)
    await db.etl_runs.create_index([("source", 1), ("started_at", -1)])
    await db.analyses.create_index([("kind", 1), ("params", 1)], unique=True) # Each analysis with the same parameters is stored only once, so params is their id, but we also check for kind as well, and they are dependent (each analysis' type param elements are different), so we pick a compoosite index.

     # User and token indexes: MongoDB deletes the tokens by itself when they expire (expireAfterSeconds).
    await db.users.create_index("username", unique=True)
    await db.refresh_tokens.create_index("jti", unique=True)
    await db.refresh_tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.usage.create_index("time", expireAfterSeconds=30 * 24 * 3600) # Used to delete logging lines after a month.
    
    # First administrator: without it nobody could give the admin role to anyone.
    if settings.admin_username and settings.admin_password:
        try:
            await MongoRepository(db).create_user(settings.admin_username, hash_password(settings.admin_password), "admin", "Administrator")
        except AlreadyExists: # Created in a previous start, we don't need to handle.
            pass

    # Starts the periodic etl runs in the background (provided they have a valid interval_minutes value, as it will be used to wait between runs of the same source, can be used in testing to avoid the scheduling).
    app.state.db = db
    app.state.http = AsyncClient()
    scheduler = None
    if settings.etl_interval_minutes > 0:
        scheduler = create_task(schedule_runs(MongoRepository(db), app.state.http, settings))
    yield

    # Stops the scheduler if it was running: the app is finishing.
    if scheduler: scheduler.cancel()
    await app.state.http.aclose()
    await mongo.close()