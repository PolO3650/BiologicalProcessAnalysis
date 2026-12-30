"""Load test that simulates a simple usage flow: users who look at pathways and occasionally run a connection analysis."""
from os import environ
from random import choice
from locust import HttpUser, between, task, events
from requests import post

PATHWAYS = ["R-HSA-70171", "R-HSA-70263", "R-HSA-71336", "R-HSA-71403"] # Selected pathways from catalog.json.

# Function that only runs once when the test starts, used to create the only user used for this test, as it will be reused (the test behaves the same with the same user logging in N times than creating N users and logging in once per user).
@events.test_start.add_listener
def create_account(environment):
    post(f"{environment.host}/auth/register", json={"username": "loadtest", 
        "password": environ["LOADTEST_PASSWORD"], "display_name": "loadtest"})
    
class Visitor(HttpUser):
    wait_time = between(1, 2) # Seconds that each user waits between a request and the next one.

    # Runs once per every simulated user at the beginning: logs in, and makes sure the future requests will have the access token available.
    def on_start(self):
        response = self.client.post("/auth/login", data={"username": "loadtest", "password": environ["LOADTEST_PASSWORD"]})
        response.raise_for_status() # Check to avoid register failures interfering with the test flow.
        self.client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"

    @task(3) # Relation with the connection method: for every 3 pathway calls, connection is called once.
    def pathway(self): # The pathway is randomly selected each time (it won't affect anything).
        self.client.get(f"/pathways/{choice(PATHWAYS)}", name="/pathways/[id]") # Added to combine results more easily later on.

    @task(1) # Relation with the pathway method: for each connection call, pathway is called three times.
    def connection(self): # Always with the same pathways, unlike the no_cache value, that depends on the execution line.
        self.client.get("/analytics/connection", params={"start": PATHWAYS[0], "goal": PATHWAYS[-1], 
            "no_cache": environ.get("NO_CACHE", False)}, name="/analytics/connection")