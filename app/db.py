"""Application lifespan: one MongoDB client and one HTTP client for the whole process."""
from logging import basicConfig
from contextlib import asynccontextmanager
from httpx import AsyncClient
from fastapi import FastAPI
from pymongo import AsyncMongoClient
from app.config import get_settings, get_catalog

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    get_catalog() # Catches mistakes in the catalog early.
    basicConfig(level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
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

    # Genes indexes: unique id index, indexes to speed up the sorting by symbol and the filter by specific chromosomes.
    await db.genes.create_index("gene_id", unique=True)
    await db.genes.create_index("symbol")
    await db.genes.create_index("chromosome")

    await db.etl_runs.create_index("run_id", unique=True)
    await db.etl_runs.create_index([("source", 1), ("started_at", -1)])
    app.state.db = db
    app.state.http = AsyncClient()
    yield
    await app.state.http.aclose()
    await mongo.close()