from datetime import timedelta
from jwt import encode, decode
from app.config import get_settings
from app.security import create_token
from tests.conftest import login, POL
from pytest import mark

# Names changed, constant user defined, no need to pass the fixture as a parameter with the decorator, also display name got added to the tests.
def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

def test_register_login_other(anonymous):
    created = anonymous.post("/auth/register", json={"username": "marc", "password": "marc-password", "display_name": "marc"})
    assert created.status_code == 201
    assert created.json()["role"] == "user" and "password_hash" not in created.json()
    assert anonymous.get("/auth/me", headers=login(anonymous, "marc", "marc-password")).json()["username"] == "marc"
    assert anonymous.get("/auth/me", headers=login(anonymous, "marc", "marc-password")).json()["display_name"] == "marc"

@mark.usefixtures("pol")
def test_register_rejects_duplicates_and_weak_passwords(anonymous):
    again = anonymous.post("/auth/register", json={"username": POL["username"], "password": "another-one", "display_name": POL["display_name"]})
    assert again.status_code == 409
    weak = anonymous.post("/auth/register", json={"username": "andreu", "password": "short", "display_name": "andreu"})
    assert weak.status_code == 422
    assert weak.json()["detail"].startswith("password:") # Verification of the custom error format.

def test_nobody_can_register_as_admin(anonymous):
    body = {"username": "andreu", "password": "andreu-password", "role": "admin"}
    assert anonymous.post("/auth/register", json=body).json()["role"] == "user"

@mark.usefixtures("pol")
def test_wrong_password_and_unknown_user_look_the_same(anonymous):
    wrong = anonymous.post("/auth/login", data={"username": "pol", "password": "nope-nope"})
    unknown = anonymous.post("/auth/login", data={"username": "nobody", "password": "nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()

def test_no_token_is_401_and_wrong_role_is_403(anonymous, pol):
    assert anonymous.get("/pathways").status_code == 401
    assert anonymous.get("/pathways", headers=pol).status_code == 200
    # Pol isn't admin so he can't see the user list or do any etl runs.
    assert anonymous.get("/users", headers=pol).status_code == 403 
    assert anonymous.post("/etl/reactome/run", headers=pol).status_code == 403
    assert anonymous.post("/etl/uniprot/run", headers=pol).status_code == 403
    assert anonymous.post("/etl/ensembl/run", headers=pol).status_code == 403

def test_profiles_and_histories_are_private(client, pol):
    client.post("/auth/register", json={"username": "andreu", "password": "andreu-password", "display_name": "andreu"})
    andreu = login(client, "andreu", "andreu-password")
    assert client.get("/users/pol", headers=pol).json()["username"] == "pol"
    assert client.get("/users/pol", headers=pol).json()["display_name"] == "pol"
    assert client.get("/users/andreu", headers=pol).status_code == 403
    assert client.get("/users/pol/history", headers=andreu).status_code == 403
    assert client.get("/users/nobody").status_code == 404
    assert client.get("/users/pol").status_code == 200 # admin by default.

@mark.usefixtures("pol")
def test_logout_invalidates_the_refresh_token(anonymous):
    tokens = anonymous.post("/auth/login", data=POL).json()
    body = {"refresh_token": tokens["refresh_token"]}
    assert anonymous.post("/auth/logout", json=body).status_code == 204
    assert anonymous.post("/auth/refresh", json=body).status_code == 401
    assert anonymous.post("/auth/logout", json=body).status_code == 401
    # The access token lives on until it expires: that is why it is short.
    assert anonymous.get("/auth/me", headers=bearer(tokens["access_token"])).status_code == 200

@mark.usefixtures("pol")
def test_refresh_token_only_works_once(anonymous):
    tokens = anonymous.post("/auth/login", data=POL).json()
    body = {"refresh_token": tokens["refresh_token"]}
    renewed = anonymous.post("/auth/refresh", json=body)
    assert renewed.status_code == 200
    assert anonymous.post("/auth/refresh", json=body).status_code == 401 # It has already been used.
    assert anonymous.get("/auth/me", headers=bearer(renewed.json()["access_token"])).status_code == 200
    # A refresh token is not an access token, and the other way round.
    assert anonymous.get("/auth/me", headers=bearer(tokens["refresh_token"])).status_code == 401
    assert anonymous.post("/auth/refresh",
        json={"refresh_token": tokens["access_token"]}).status_code == 401
    
def test_deleted_users_cannot_log_in(client, pol):
    assert client.delete("/users/pol", headers=pol).status_code == 204
    assert client.get("/auth/me", headers=pol).status_code == 401 # The token also stops working.
    assert client.post("/auth/login", data=POL).status_code == 401 # The username is marked as unusable.
    assert client.post("/auth/register", json=POL).status_code == 409 # A deleted user's username can't be used anymore.
    assert client.delete("/users/admin").status_code == 409 # An administrator can't delete themselves.

def test_tampered_expired_and_unsigned_tokens_are_rejected(anonymous, pol):
    settings = get_settings()
    good = pol["Authorization"].removeprefix("Bearer ")
    header, payload, signature = good.split(".")
    tampered = ".".join([header, payload, signature[:-2] + ("AA" if signature[-2:] != "AA" else "BB")])
    expired, _, _ = create_token("pol", "user", "access", timedelta(seconds=-1), settings)
    claims = {"sub": "pol", "type": "access", "jti": "x", "exp": 9999999999}
    forged = encode(claims, "a-different-secret-of-at-least-32-bytes", algorithm="HS256")
    unsigned = encode(claims, None, algorithm="none")
    for token in (tampered, expired, forged, unsigned, "not-a-token"):
        assert anonymous.get("/auth/me", headers=bearer(token)).status_code == 401

@mark.usefixtures("pol")
def test_login_returns_role_and_expiry(anonymous):
    tokens = anonymous.post("/auth/login", data=POL).json()
    assert tokens["role"] == "user" and tokens["expires_in"] == 15 * 60
    assert tokens["token_type"] == "bearer"

def test_role_change_takes_effect_without_a_new_token(client, pol):
    assert client.get("/users", headers=pol).status_code == 403
    assert client.put("/users/pol/role", json={"role": "admin"}, headers=pol).status_code == 403 # A user can't promote itself.
    assert client.put("/users/pol/role", json={"role": "admin"}).status_code == 200 # The administrator can promote others.
    assert client.get("/users", headers=pol).status_code == 200 # Same token as before.