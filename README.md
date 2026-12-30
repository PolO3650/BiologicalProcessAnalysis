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

## Example API calls (Docker)

```bash
# Create an account (example_user).
curl -X POST localhost:8000/auth/register -H "Content-Type: application/json" -d '{"username": "example_user", "password": "example_user-password", "display_name": "Example user"}'

# Log in and save the access token.
TOKEN=$(curl -s -X POST localhost:8000/auth/login -d "username=example_user&password=example_user-password" | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])")

# Fetches the data of one pathway: glycolysis.
curl localhost:8000/pathways/R-HSA-70171 -H "Authorization: Bearer $TOKEN"

# Analysis: the five molecules that take part in the most steps.
curl "localhost:8000/analytics/hubs?limit=5" -H "Authorization: Bearer $TOKEN"

# Analysis: how is glucose connected to the citric acid cycle?
curl "localhost:8000/analytics/connection?start=CHEBI:4167&goal=R-HSA-71403" -H "Authorization: Bearer $TOKEN"

# Log in as admin in order to run the last command (fetch source data).
ADMIN_TOKEN=$(curl -s -X POST localhost:8000/auth/login -d "username=admin&password=<your ADMIN_PASSWORD>" | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])")

# Load the data of a source (it needs an administrator's token)
curl -X POST localhost:8000/etl/reactome/run -H "Authorization: Bearer $ADMIN_TOKEN"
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

For Docker, use the same commands, but add ```docker compose exec -e``` before each one (with -e to to pass the environment variable correctly), api before locust, and remove the html part at the end to see the results in the terminal.