from datetime import datetime, timedelta, timezone
from pwdlib import PasswordHash
from uuid import uuid4
from jwt import InvalidTokenError, encode, decode
from app.config import Settings

ALGORITHM = "HS256" 
password_hash = PasswordHash.recommended() # Argon2, with a random salt per password.
DUMMY_HASH = password_hash.hash("not-a-real-password")

def hash_password(password: str) -> str:
    return password_hash.hash(password)

def verify_password(password: str, stored_hash: str | None) -> bool:
    """Always spends the same effort, so response time does not reveal whether the user exists."""
    return password_hash.verify(password, stored_hash or DUMMY_HASH) and stored_hash is not None

def create_token(username: str, role: str, kind: str, lifetime: timedelta,
    settings: Settings) -> tuple[str, str, datetime]:
    """Returns the signed token, its unique identifier (jti) and its expiry time."""
    currently = datetime.now(timezone.utc)
    jti, expires = uuid4().hex, currently + lifetime
    claims = {"sub": username, "role": role, "type": kind, "jti": jti, "iat": currently, "exp": expires}
    return encode(claims, settings.jwt_secret, algorithm=ALGORITHM), jti, expires

def decode_token(token: str, kind: str, settings: Settings) -> dict:
    """Verifies signature and expiry, and that the token is of the expected kind. Raises jwt.exceptions.InvalidTokenError on any problem."""
    claims = decode(token, settings.jwt_secret, 
        algorithms=[ALGORITHM], options={"require": ["sub", "exp", "type", "jti"]})
    if claims["type"] != kind:
        raise InvalidTokenError(f"Expected a token of type '{kind}'")
    return claims