import pytest

LLEIDA = {"station_id": "lleida-01", "name": "Lleida - Cappont",
          "latitude": 41.61, "longitude": 0.62}
OBS = {"time": "2026-11-26T15:00:00Z", "temperature_c": 12.4, "humidity_pct": 71}


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["database"] == "ok"
    assert body["sources"]["open-meteo"]["last_run_status"] is None     # no run yet


def test_create_and_get_station(client):
    response = client.post("/stations", json=LLEIDA)
    assert response.status_code == 201
    assert response.headers["location"] == "/stations/lleida-01"
    assert client.get("/stations/lleida-01").json()["name"] == "Lleida - Cappont"


def test_duplicate_station_is_a_conflict(client):
    client.post("/stations", json=LLEIDA)
    assert client.post("/stations", json=LLEIDA).status_code == 409


def test_unknown_station_is_not_found(client):
    assert client.get("/stations/mars-01").status_code == 404


@pytest.mark.parametrize("field, value", [
    ("latitude", 123), ("longitude", -500), ("name", ""), ("station_id", "Lleida 01")])
def test_invalid_station_is_rejected(client, field, value):
    response = client.post("/stations", json={**LLEIDA, field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


def test_list_is_paginated(client):
    for i in range(5):
        client.post("/stations", json={**LLEIDA, "station_id": f"station-{i}"})
    page = client.get("/stations", params={"limit": 2, "offset": 4}).json()
    assert page["total"] == 5 and len(page["items"]) == 1
    assert client.get("/stations", params={"limit": 0}).status_code == 422


def test_replace_station(client):
    client.post("/stations", json=LLEIDA)
    body = {"name": "Lleida - Campus", "latitude": 41.6, "longitude": 0.6}
    response = client.put("/stations/lleida-01", json=body)
    assert response.status_code == 200 and response.json()["name"] == "Lleida - Campus"
    assert client.put("/stations/mars-01", json=body).status_code == 404


def test_delete_is_idempotent_in_effect(client):
    client.post("/stations", json=LLEIDA)
    assert client.delete("/stations/lleida-01").status_code == 204
    assert client.delete("/stations/lleida-01").status_code == 404   # already gone
    assert client.get("/stations/lleida-01").status_code == 404


def test_observations(client):
    client.post("/stations", json=LLEIDA)
    assert client.post("/stations/lleida-01/observations", json=OBS).status_code == 201
    assert client.post("/stations/lleida-01/observations", json=OBS).status_code == 409
    assert client.post("/stations/mars-01/observations", json=OBS).status_code == 404
    page = client.get("/stations/lleida-01/observations").json()
    assert page["total"] == 1 and page["items"][0]["temperature_c"] == 12.4


def test_observation_needs_a_timezone(client):
    client.post("/stations", json=LLEIDA)
    naive = {**OBS, "time": "2026-11-26T15:00:00"}
    assert client.post("/stations/lleida-01/observations", json=naive).status_code == 422
