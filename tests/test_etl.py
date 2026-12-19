from datetime import datetime, timedelta, timezone

import httpx

from app.config import Settings, get_settings
from app.main import app
from app.routers.etl import get_http

LLEIDA = {"station_id": "lleida-01", "name": "Lleida - Cappont",
          "latitude": 41.61, "longitude": 0.62}
TREMP = {"station_id": "tremp-01", "name": "Tremp", "latitude": 42.17, "longitude": 0.89}
YESTERDAY = (datetime.now(timezone.utc) - timedelta(days=1)).replace(
    hour=0, minute=0, second=0, microsecond=0)


def meteo_payload() -> dict:
    hours = [YESTERDAY + timedelta(hours=h) for h in range(48)]     # yesterday and today
    return {"hourly": {
        "time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
        "temperature_2m": [10.0 + h.hour for h in hours],
        "relative_humidity_2m": [None if h.hour == 3 else 60 for h in hours]}}


def use_fake_meteo(handler) -> None:
    """Replace the real HTTP client by one that answers from a local function."""
    fake = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_http] = lambda: fake
    app.dependency_overrides[get_settings] = lambda: Settings(meteo_backoff_s=0,
                                                              meteo_max_attempts=3)


def run(client) -> dict:
    """Start a run and return its final state. TestClient waits for background tasks."""
    started = client.post("/etl/open-meteo/run")
    assert started.status_code == 202 and started.json()["status"] == "running"
    return client.get(started.headers["location"]).json()


def test_run_is_accepted_and_idempotent(client):
    use_fake_meteo(lambda request: httpx.Response(200, json=meteo_payload()))
    client.post("/stations", json=LLEIDA)

    first = run(client)
    assert first["status"] == "succeeded" and first["finished_at"] is not None
    assert first["inserted"] == first["fetched"] > 20
    second = run(client)
    assert second["inserted"] == 0                      # nothing new: no duplicates
    total = client.get("/stations/lleida-01/observations").json()["total"]
    assert total == first["fetched"]


def test_transient_failures_are_retried(client):
    calls = []

    def flaky(request):
        calls.append(request)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, json=meteo_payload())

    use_fake_meteo(flaky)
    client.post("/stations", json=LLEIDA)
    assert run(client)["status"] == "succeeded"
    assert len(calls) == 3


def test_client_errors_are_not_retried(client):
    calls = []

    def rejects(request):
        calls.append(request)
        return httpx.Response(400, json={"error": True, "reason": "bad latitude"})

    use_fake_meteo(rejects)
    client.post("/stations", json=LLEIDA)
    result = run(client)
    assert result["status"] == "failed" and "HTTP 400" in result["errors"][0]
    assert len(calls) == 1


def test_one_station_failing_gives_a_partial_run(client):
    def only_lleida(request):
        if request.url.params["latitude"] == "42.17":
            raise httpx.ConnectTimeout("simulated timeout")
        return httpx.Response(200, json=meteo_payload())

    use_fake_meteo(only_lleida)
    client.post("/stations", json=LLEIDA)
    client.post("/stations", json=TREMP)
    result = run(client)
    assert result["status"] == "partial" and result["stations"] == 2
    assert result["errors"] == ["tremp-01: unavailable (ConnectTimeout)"]


def test_outage_keeps_serving_stored_data(client):
    use_fake_meteo(lambda request: httpx.Response(200, json=meteo_payload()))
    client.post("/stations", json=LLEIDA)
    run(client)

    def down(request):
        raise httpx.ConnectTimeout("simulated timeout")

    use_fake_meteo(down)
    assert run(client)["status"] == "failed"
    assert client.get("/stations/lleida-01/observations").json()["total"] > 20   # still there
    health = client.get("/health").json()
    assert health["status"] == "degraded"
    source = health["sources"]["open-meteo"]
    assert source["last_run_status"] == "failed" and source["last_success"] is not None
    assert "ConnectTimeout" in source["last_error"]


def test_results_and_history(client):
    use_fake_meteo(lambda request: httpx.Response(200, json=meteo_payload()))
    assert client.get("/etl/open-meteo/results").status_code == 404      # no run yet
    ids = [run(client)["run_id"] for _ in range(3)]
    assert client.get("/etl/open-meteo/results").json()["run_id"] == ids[-1]
    page = client.get("/etl/open-meteo/history", params={"limit": 2}).json()
    assert page["total"] == 3 and [r["run_id"] for r in page["items"]] == ids[:0:-1]
    assert client.post("/etl/meteocat/run").status_code == 404           # unknown source
    assert client.get("/etl/open-meteo/runs/nope").status_code == 404


def test_daily_summary(client):
    use_fake_meteo(lambda request: httpx.Response(200, json=meteo_payload()))
    client.post("/stations", json=LLEIDA)
    run(client)
    day = YESTERDAY.date().isoformat()

    summary = client.get("/stations/lleida-01/summary/daily", params={"start": day, "end": day}).json()
    assert len(summary) == 1
    assert summary[0]["day"] == day and summary[0]["observations"] == 23     # hour 3 had no humidity
    assert summary[0]["temperature_min"] == 10.0 and summary[0]["temperature_max"] == 33.0

    bad = client.get("/stations/lleida-01/summary/daily", params={"start": day, "end": "2020-01-01"})
    assert bad.status_code == 422
    assert client.get("/stations/mars-01/summary/daily",
                      params={"start": day, "end": day}).status_code == 404
