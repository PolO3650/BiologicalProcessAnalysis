from os import environ

# Test configuration that needs to be set before the application is imported.
environ["MONGODB_DB"] = "bioprocesses_test" # Test database, independent from the main one.
environ["JWT_SECRET"] = "test-secret-not-used-anywhere-else-0123456789"
environ["ADMIN_USERNAME"] = "admin"
environ["ADMIN_PASSWORD"] = "admin-password"
environ["ETL_INTERVAL_MINUTES"] = "0" # Used to disable the scheduler so this doesn't call the APIs.

from pytest import fixture
from fastapi.testclient import TestClient
from pymongo import MongoClient
from app.config import get_settings
from app.main import app # It needs to go after the env variables configuration to not use the main ones.

# Constant user.
POL = {"username": "pol", "password": "pol-password", "display_name": "pol"}

def login(client: TestClient, username: str, password: str) -> dict:
    response = client.post("/auth/login", data={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}

@fixture
def anonymous():
    """A client with no credentials, on an empty database."""
    settings = get_settings()
    with MongoClient(settings.mongodb_uri) as mongo:
        mongo.drop_database(settings.mongodb_db)
    with TestClient(app) as test_client: # "with" runs the application lifespan.
        yield test_client
    app.dependency_overrides.clear() 

@fixture
def client(anonymous):
    """The same client, logged in as the administrator."""
    anonymous.headers.update(login(anonymous, "admin", "admin-password"))
    return anonymous

@fixture
def pol(anonymous):
    """Authorization headers of a standard user."""
    anonymous.post("/auth/register", json=POL)
    return login(anonymous, "pol", "pol-password")

@fixture
def db(anonymous):
    """Used to insert the data a test needs without running the ETLs in the test database."""
    settings = get_settings()
    with MongoClient(settings.mongodb_uri) as mongo:
        yield mongo[settings.mongodb_db]