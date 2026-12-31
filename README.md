# BioTrace README

BioTrace is an API intended for users that want to learn more about biological processes or brush up their processes knowledge, both through its exploration and analysis features. To do so, it combines data from 3 public APIs: Reactome (pathways and reactions), Uniprot (proteins) and Ensembl (genes).

## Setup

Download the repository code and make your own env file from the example, as it is required for proper functioning.

```bash
git clone https://github.com/PolO3650/BiologicalProcessAnalysis.git
cd BiologicalProcessAnalysis
cp .env.example .env
```

Open `.env` and fill in `JWT_SECRET` (with the command below, using secrets for better security) and `ADMIN_PASSWORD` (free choice).
```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Then start everything with Docker:

```bash
docker compose up --build
```

You can access the website through http://localhost:8080, and you can go read the API documentation through
http://localhost:8000/docs.

The first start takes about 15 minutes to load all the data in the background (each API has its own rate (requests/s) limit which needs to be respected), and the first run starts from scratch (empty database).

### Without Docker

You need at least Python 3.12 to run the project, and a MongoDB database, with its address in `MONGODB_URI` (MongoDB Atlas is recommended for this purpose). Then, run the commands below to deploy the API.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
fastapi run app/main.py
```

Then, in another terminal, run the following commands to access the website's pages, through http://localhost:5173:

```bash
cd frontend
python3 -m http.server 5173
```

## Example API calls and their results (Docker)

### Create an account (example_user)

```bash
curl -X POST localhost:8000/auth/register -H "Content-Type: application/json" -d '{"username": "example_user", "password": "example_user-password", "display_name": "Example user"}'
```

The result for the whole command:

```json
{"username":"example_user",
"role":"user",
"display_name":"Example user",
"created_at":"2026-12-31T12:28:56.718188Z"}
```

### Log in and save the access token

```bash
TOKEN=$(curl -s -X POST localhost:8000/auth/login -d "username=example_user&password=example_user-password" | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])")
```

The result for the curl only, before the pipleine:

```json
{"access_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJleGFtcGxlX3VzZXIiLCJyb2xlIjoidXNlciIsInR5cGUiOiJhY2Nlc3MiLCJqdGkiOiJlNDk4MjJlNWIyM2Q0OWQ4OThlYjk3NDNlNjZhMzI4YiIsImlhdCI6MTc5ODcyMDY3MCwiZXhwIjoxNzk4NzIxNTcwfQ.cG1QZU3Mqs0xelV_GFTX_Z-f-USgUXNGK9UDPXId0Qo",
"refresh_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJleGFtcGxlX3VzZXIiLCJyb2xlIjoidXNlciIsInR5cGUiOiJyZWZyZXNoIiwianRpIjoiNzExMzI4YTU0M2M3NDkzM2E3MGZhNTMzYzEwNTg0MjYiLCJpYXQiOjE3OTg3MjA2NzAsImV4cCI6MTc5OTMyNTQ3MH0.oxMVoZ-soOEZ2COCT-2FB3F7Kz1E1izvIjrdkBHYdqg",
"token_type":"bearer",
"expires_in":900,
"role":"user"}
```

### Fetches the data of one pathway: glycolysis

```bash
curl localhost:8000/pathways/R-HSA-70171 -H "Authorization: Bearer $TOKEN"
```

The result of the whole command:

```json
{"st_id":"R-HSA-70171",
"version":10,
"name":"Glycolysis",
"summary":"The reactions of glycolysis (e.g., van Wijk and van Solinge 2005) convert glucose 6-phosphate to pyruvate. The entire process is cytosolic. Glucose 6-phosphate is reversibly isomerized to form fructose 6-phosphate. Phosphofructokinase 1 catalyzes the physiologically irreversible phosphorylation of fructose 6-phosphate to form fructose 1,6-bisphosphate. In six reversible reactions, fructose 1,6-bisphosphate is converted to two molecules of phosphoenolpyruvate and two molecules of NAD+ are reduced to NADH + H+. Each molecule of phosphoenolpyruvate reacts with ADP to form ATP and pyruvate in a physiologically irreversible reaction. Under aerobic conditions the NADH +H+ can be reoxidized to NAD+ via electron transport to yield additional ATP, while under anaerobic conditions or in cells lacking mitochondria NAD+ can be regenerated via the reduction of pyruvate to lactate.",
"category":"Carbohydrate metabolism",
"compartments":["cytosol"],
"entry_steps":["R-HSA-163750","R-HSA-70262","R-HSA-163773","R-HSA-70420","R-HSA-6799604","R-HSA-170799","R-HSA-5696021"],
"entry_rule":"no_predecessor",
"papers_per_year":[
    {"year":1948,"count":2},
    {"year":1958,"count":1},
    {"year":1968,"count":1},
    {"year":1972,"count":3},
    {"year":1973,"count":1},
    {"year":1974,"count":2},
    {"year":1976,"count":2},
    {"year":1980,"count":3},
    {"year":1981,"count":1},
    {"year":1982,"count":1},
    {"year":1983,"count":1},
    {"year":1984,"count":2},
    {"year":1986,"count":1},
    {"year":1987,"count":2},
    {"year":1988,"count":8},
    {"year":1989,"count":1},
    {"year":1991,"count":3},
    {"year":1993,"count":2},
    {"year":1994,"count":2},
    {"year":1995,"count":5},
    {"year":1998,"count":3},
    {"year":1999,"count":5},
    {"year":2000,"count":1},
    {"year":2001,"count":3},
    {"year":2002,"count":1},
    {"year":2003,"count":3},
    {"year":2004,"count":2},
    {"year":2005,"count":6},
    {"year":2007,"count":1},
    {"year":2008,"count":2},
    {"year":2012,"count":2},
    {"year":2013,"count":1},
    {"year":2015,"count":1},
    {"year":2019,"count":1},
    {"year":2021,"count":1},
    {"year":2022,"count":1}],
"diagram_url":"https://reactome.org/ContentService/exporter/diagram/R-HSA-70171.png"}
```

### Analysis: the five molecules that take part in the most steps

```bash
curl "localhost:8000/analytics/hubs?limit=5" -H "Authorization: Bearer $TOKEN"
```

The result of the whole command:

```json
{"items":[
    {"mol_id":"CHEBI:57288",
    "kind":"small_molecule",
    "name":"acetyl-CoA(4-)",
    "step_count":18,
    "pathway_count":4},

    {"mol_id":"P46976",
    "kind":"protein",
    "name":"GYG1",
    "step_count":16,
    "pathway_count":2},

    {"mol_id":"CHEBI:58225",
    "kind":"small_molecule",
    "name":"alpha-D-glucose 6-phosphate(2-)",
    "step_count":13,
    "pathway_count":5},
    
    {"mol_id":"CHEBI:59776",
    "kind":"small_molecule",
    "name":"D-glyceraldehyde 3-phosphate(2-)",
    "step_count":13,
    "pathway_count":3},
    {"mol_id":"O15488",
    "kind":"protein",
    "name":"GYG2",
    "step_count":13,
    "pathway_count":2}],
"total":510,
"limit":5,
"offset":0,
"sources":
    {"reactome":
        {"last_run_status":"skipped",
        "last_checked":"2026-12-31T12:27:12.145000Z",
        "last_changed":"2026-12-28T19:14:49.262000Z",
        "last_error":null,
        "release":"99"}}}
```

### Analysis: how is glucose connected to the citric acid cycle?

```bash
curl "localhost:8000/analytics/connection?start=CHEBI:4167&goal=R-HSA-71403" -H "Authorization: Bearer $TOKEN"
```

The result for the whole command:

```json
{"found":true,
"cutoff":false,
"steps":[
    {"kind":"small_molecule",
    "entity_id":"CHEBI:4167",
    "name":"D-glucopyranose",
    "relation":null},
    
    {"kind":"reaction",
    "entity_id":"R-HSA-198458",
    "name":"Efflux of Glc from the endoplasmic reticulum",
    "relation":"takes part in"},
    
    {"kind":"pathway",
    "entity_id":"R-HSA-70263",
    "name":"Gluconeogenesis",
    "relation":"is part of"},
    
    {"kind":"reaction",
    "entity_id":"R-HSA-70501",
    "name":"PC carboxylates PYR to OA",
    "relation":"starts with"},
    
    {"kind":"reaction",
    "entity_id":"R-HSA-70975",
    "name":"CS acetylates OA to citrate",
    "relation":"is followed by"},
    
    {"kind":"pathway",
    "entity_id":"R-HSA-71403",
    "name":"Citric acid cycle (TCA cycle)",
    "relation":"is part of"}],
    
"sources":{
    "reactome":
        {"last_run_status":"skipped",
        "last_checked":"2026-12-31T12:27:12.145000Z",
        "last_changed":"2026-12-28T19:14:49.262000Z",
        "last_error":null,
        "release":"99"},

    "uniprot":
        {"last_run_status":"skipped",
        "last_checked":"2026-12-31T12:27:13.279000Z",
        "last_changed":"2026-12-28T19:20:08.195000Z",
        "last_error":null,
        "release":"2026_04"},

    "ensembl":
        {"last_run_status":"skipped",
        "last_checked":"2026-12-31T12:27:13.819000Z",
        "last_changed":"2026-12-28T19:26:22.542000Z",
        "last_error":null,
        "release":"116"}}}
```

### Log in as admin in order to run the last command (fetch source data).

```bash
ADMIN_TOKEN=$(curl -s -X POST localhost:8000/auth/login -d "username=admin&password=<your ADMIN_PASSWORD>" | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])")
```

The result for the curl only, before the pipleine, with the real admin password:

```json
{"access_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhZG1pbiIsInJvbGUiOiJhZG1pbiIsInR5cGUiOiJhY2Nlc3MiLCJqdGkiOiI4NTc1ZjljYTY3N2I0ZmQ4YWFkMmQ3N2VmMjA2MzZkNSIsImlhdCI6MTc5ODcyMjAzNiwiZXhwIjoxNzk4NzIyOTM2fQ.jGUpnEcRePubZwWa0LcVZT9N7ApFymrjebhcCvUDTZs",
"refresh_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhZG1pbiIsInJvbGUiOiJhZG1pbiIsInR5cGUiOiJyZWZyZXNoIiwianRpIjoiN2VjZjYxM2RlYWE0NDU3NDk2ZTgwMWUxODJmZGRjZDgiLCJpYXQiOjE3OTg3MjIwMzYsImV4cCI6MTc5OTMyNjgzNn0.ylRdwWNZ6XfkDfZB4mGDkb-II8vp2EU8EtOq9PzeoAk",
"token_type":"bearer",
"expires_in":900,
"role":"admin"}
```

### Load the data of a source (it needs an administrator's token)

```bash
curl -X POST localhost:8000/etl/reactome/run -H "Authorization: Bearer $ADMIN_TOKEN"
```

The result for the whole command:

```json
{"run_id":"1cd6a7b97c284531bc241e0f95ffc708",
"source":"reactome",
"status":"running",
"force":false,
"release":null,
"started_at":"2026-12-31T13:04:42.406970Z",
"finished_at":null,
"items":0,
"fetched":0,
"inserted":0,
"updated":0,
"missing":0,
"errors":[]}
```

### Get the data of a previous etl run by id 

```bash
curl localhost:8000/etl/reactome/runs/<run_id> -H "Authorization: Bearer $ADMIN_TOKEN"
```

The result for the whole command using the run for the previous command:

```json
{"run_id":"1cd6a7b97c284531bc241e0f95ffc708",
"source":"reactome",
"status":"skipped",
"force":false,
"release":"99",
"started_at":"2026-12-31T13:04:42.406000Z",
"finished_at":"2026-12-31T13:04:43.488000Z",
"items":0,
"fetched":0,
"inserted":0,
"updated":0,
"missing":0,
"errors":[]}
```

## Tests

They need a separate MongoDB to avoid interference with real data, and you run them all at once with the command below. If you are running the project without Docker, then pick the second command.

```bash
docker compose exec api python -m pytest tests -v
```

```bash
python3 -m pytest tests -v
```

## Load test

With the API running and without Docker, run:

```bash
LOADTEST_PASSWORD=loadtest-pass locust -H http://localhost:8000 --headless -u 10 -r 5 --reset-stats -t 75s --html cache_10.html
LOADTEST_PASSWORD=loadtest-pass locust -H http://localhost:8000 --headless -u 50 -r 5 --reset-stats -t 75s --html cache_50.html
LOADTEST_PASSWORD=loadtest-pass NO_CACHE=1 locust -H http://localhost:8000 --headless -u 10 -r 5 --reset-stats -t 75s --html no_cache_10.html
LOADTEST_PASSWORD=loadtest-pass NO_CACHE=1 locust -H http://localhost:8000 --headless -u 50 -r 5 --reset-stats -t 75s --html no_cache_50.html
```

They simulate a user log in different places 10 or 50 times (same user), fetching pathway data and occasionally running the connection analysis, with and without caching, storing the results in html files to compare them afterwards.

For Docker, use the same commands, but add ```docker compose exec``` before each one (with -e behimd every environment variable to pass it correctly), api before locust, and remove the html part at the end to see the results in the terminal.

# Logging and error format examples

Logging examples:
```json
{"timestamp":"2026-12-24T19:08:19.542+00:00",
"level":"INFO",
"service":"bioprocesses",
"logger":"bioprocesses.access",
"message":"request completed",
"request_id":"1eecd74404df4631943a9241e17f0c78", "correlation_id":"1eecd74404df4631943a9241e17f0c78",
"method":"GET",
"route":"/analytics/hubs",
"status":200,
"duration_ms":258.75,
"username":"test_again"}
```

```json
{"timestamp":"2026-12-24T19:07:06.023+00:00",
"level":"INFO",
"service":"bioprocesses",
"logger": "bioprocesses.etl",
"message": "ETL run 9658ad00800c4ba2af30b669a4dd1927 finished: skipped, {'items': 0, 'fetched': 0, 'inserted': 0, 'updated': 0, 'missing': 0}, 0 errors (reactome)",
"request_id": "-",
"correlation_id": "-"}
```

Error examples:
```json
{"detail":"Incorrect username or password"}
```

```json
{"detail":"Pathway 'R-HSA-1' not found"}
```

```json
{"detail":"limit: Input should be less than or equal to 100"}
```