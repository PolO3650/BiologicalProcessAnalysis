from json import loads
from httpx import AsyncClient, ConnectTimeout, MockTransport, Request, Response
from app.config import Settings, get_settings
from app.main import app
from app.routers.etl import get_http

# Constants used for the ensembl test (genes for those two proteins and their symbols and paralogues (also the proteins' names)).
HK1, HK2, TPI1 = "ENSG00000156515", "ENSG00000159399", "ENSG00000111669"
SYMBOLS = {HK1: "HK1", HK2: "HK2", TPI1: "TPI1"}
PARALOGUES = {HK1: [(HK2, 73.0)], HK2: [(HK1, 73.0)], TPI1: []} # TPI1 has no similar genes.
FULL_NAMES = {HK1: "Hexokinase-1", HK2: "Hexokinase-2", TPI1: "Triosephosphate isomerase"}

# Method that mocks ensembl results returning the data in json, ensembl format, with the gene attributes required by the real methods, so that the real code can build the gene models as if it was real data.
def gene(gene_id: str) -> dict:
    return {"id": gene_id, "display_name": SYMBOLS[gene_id],
        "version": 1, "seq_region_name": "10", "start": 100, "end": 199}

# Method that provides the proteins (mocks, with simplified values, skipping the ones with default values defined that we are not interested in (diseases, locations, papers, ...)) codified by the mock genes that would be stored in the database by the Uniprot ETL (which would have run before the ensembl one).
def protein(mol_id: str, mol_name: str, gene_id: str, gene_name: str) -> dict:
    return {"mol_id": mol_id, "kind": "protein", "name": gene_name, "is_common": False, "protein": {
        "protein_id": mol_id, "full_name": mol_name, "gene_id": gene_id, "length": 30, "version": 1}}

# Mocks the ensembl endpoints, answering each request with a default value, ideal for testing.
def fake_ensembl(request: Request) -> Response:
    path = request.url.path
    if path == "/info/data": # Asked for ensembl's release.
        return Response(200, json={"releases": [116]}) # Actual current release value.
    if path == "/lookup/id": # Asked for the genes, so it returns the ones asked for in the body, still assuming they come from the mock data.
        return Response(200, json={gene_id: gene(gene_id) for gene_id in loads(request.content)["ids"]})
    # Asked for the paralogues: it mirrors the API's answer, but only for H1 and H2.
    if path.startswith("/homology/id/human/"):
        target = path.split("/")[-1] 
        return Response(200, json={"data": [{"homologies": [{"source": 
              {"perc_id": identity}, "target": {"id": similar}} for similar, identity in PARALOGUES[target]]}]})
    return Response(404) # Any other path (wrong paths).

def use_fake_ensembl(handler) -> None:
    """Replaces the real HTTP client by one that answers from a local function."""
    fake = AsyncClient(transport=MockTransport(handler))
    app.dependency_overrides[get_http] = lambda: fake
    app.dependency_overrides[get_settings] = lambda: Settings(
        source_backoff_s=0, source_max_attempts=3, ensembl_request_pause_s=0) # We don't want pauses.

def run(client, force: bool = False) -> dict:
    """Starts a run and returns its final state. TestClient waits for background tasks."""
    started = client.post("/etl/ensembl/run", params={"force": force}) # We pass force sot that we can chooseto avoid skipping.
    assert started.status_code == 202 and started.json()["status"] == "running"
    return client.get(started.headers["location"]).json()

def test_run_loads_the_data_and_is_idempotent(client, db):
    # Prepares the execution and loads the protein required data.
    use_fake_ensembl(fake_ensembl)
    db.molecules.insert_many([protein("P19367", FULL_NAMES[HK1], HK1, SYMBOLS[HK1]), protein("P52789", FULL_NAMES[HK2], HK2, SYMBOLS[HK2]), protein("P60174", FULL_NAMES[TPI1], TPI1, SYMBOLS[TPI1])])
    # First run has no gene data (so 2 new insertions, we verify that everything also got saved correctly)
    first = run(client)
    assert first["status"] == "succeeded" and first["inserted"] == 3
    stored = client.get(f"/genes/{HK1}").json()
    assert stored["symbol"] == "HK1" and stored["length"] == 100 and stored["proteins"] == ["P19367"]
    assert stored["paralogues"] == [{"gene_id": HK2, "symbol": "HK2", "identity": 73.0, "stored": True}]
    assert client.get(f"/genes/{HK2}").json()["paralogues"][0]["gene_id"] == HK1
    assert client.get(f"/genes/{TPI1}").json()["paralogues"] == [] # A gene without paralogues is also stored.
    # Second run is skipped because the data hasn't changed, same release.
    assert run(client)["status"] == "skipped"
    # Third run, forced now, to check for idempotency, no duplicate data but same results, three genes and three runs.
    forced = run(client, force=True)
    assert forced["status"] == "succeeded" and forced["inserted"] == forced["updated"] == 0
    assert client.get("/genes").json()["total"] == 3
    assert client.get("/etl/ensembl/history").json()["total"] == 3

def test_transient_failures_are_retried(client, db):
    calls = []
    def busy(request):
        calls.append(request)
        return Response(429, headers={"Retry-After": # So that retries don't need to wait.
            "0"}) if len(calls) < 3 else fake_ensembl(request)
    use_fake_ensembl(busy)
    db.molecules.insert_many([protein("P19367", FULL_NAMES[HK1], HK1, SYMBOLS[HK1]), protein("P52789", FULL_NAMES[HK2], HK2, SYMBOLS[HK2])])
    assert run(client)["status"] == "succeeded"
    assert len(calls) == 6 # Two rejected attempts, the good one, and the rest of the run.

def test_client_errors_are_not_retried(client, db):
    calls = []
    def rejects(request): # Bad request simulation.
        calls.append(request)
        return Response(400)
    use_fake_ensembl(rejects)
    db.molecules.insert_many([protein("P19367", FULL_NAMES[HK1], HK1, SYMBOLS[HK1]), protein("P52789", FULL_NAMES[HK2], HK2, SYMBOLS[HK2])])
    result = run(client)
    assert result["status"] == "failed" and "HTTPStatusError" in result["errors"][0] # The error gets registered.
    assert len(calls) == 1 # The request is wrong (outside of retryable status) so it is not attempted again.

def test_one_part_failing_gives_a_partial_run(client, db):
    def without_hk2(request): # We cause the request to fail on purpose for HK2.
        return Response(400) if request.url.path.endswith(HK2) else fake_ensembl(request) # Its paralogues are rejected.
    use_fake_ensembl(without_hk2)
    db.molecules.insert_many([protein("P19367", FULL_NAMES[HK1], HK1, SYMBOLS[HK1]), protein("P52789", FULL_NAMES[HK2], HK2, SYMBOLS[HK2])])
    result = run(client)
    # Only one gene gets stored and the other gets rejected (simulating a bad request), so the run is only partial.
    assert result["status"] == "partial" and result["errors"] == [f"{HK2}: rejected (HTTP 400)"]
    assert client.get("/genes").json()["total"] == 1

def test_outage_keeps_serving_stored_data(client, db):
    use_fake_ensembl(fake_ensembl)
    db.molecules.insert_many([protein("P19367", FULL_NAMES[HK1], HK1, SYMBOLS[HK1]), protein("P52789", FULL_NAMES[HK2], HK2, SYMBOLS[HK2])])
    def down(_): # Connection timeout simulation.
        raise ConnectTimeout("simulated timeout")
    run(client) # First run, fetches the data.
    use_fake_ensembl(down)
    assert run(client)["status"] == "failed"
    assert client.get(f"/genes/{HK1}").status_code == 200 # Still there from the previous run.
    health = client.get("/health").json()
    source = health["sources"]["ensembl"]
    # The source is down but the run before the failure was a success, the first run changed the data.
    assert health["status"] == "degraded" and source["last_run_status"] == "failed" 
    assert "ConnectTimeout" in source["last_error"] and source["last_changed"] is not None