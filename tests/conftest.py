import os

# Test configuration. Set before the application is imported.
os.environ["MONGODB_DB"] = "weathervault_test"

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.config import get_settings
from app.main import app


@pytest.fixture
def client():
    """A client on an empty test database."""
    settings = get_settings()
    with MongoClient(settings.mongodb_uri) as mongo:
        mongo.drop_database(settings.mongodb_db)
    with TestClient(app) as test_client:                  # "with" runs the application lifespan
        yield test_client
    app.dependency_overrides.clear()
