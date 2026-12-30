"""API endpoints to register, log in and log out."""
from datetime import timedelta
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jwt.exceptions import InvalidTokenError
from app.config import Settings, get_settings
from app.deps import UNAUTHENTICATED, CurrentUser
from app.repository import AlreadyExists, MongoRepository
from app.routers.common import Repo
from app.schemas import RefreshRequest, TokenPair, User, UserCreate
from app.security import create_token, decode_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
Config = Annotated[Settings, Depends(get_settings)]

# Creates both tokens and stores the refresh one.
async def issue_tokens(username: str, role: str, repo: MongoRepository, settings: Settings) -> TokenPair:
    access_life = timedelta(minutes=settings.access_token_minutes)
    access, _, _ = create_token(username, role, "access", access_life, settings) # Only gets the fields it needs.
    refresh, jti, expires = create_token(username, role, "refresh", timedelta(days=settings.refresh_token_days), settings)
    await repo.store_refresh_token(jti, username, expires)
    return TokenPair(access_token=access, refresh_token=refresh, role=role, expires_in=int(access_life.total_seconds()))

@router.post("/register", response_model=User, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, repo: Repo):
    """Anyone can register, always as a standard user: only an administrator can change roles."""
    try:
        return await repo.create_user(data.username, hash_password(data.password), "user", data.display_name)
    except AlreadyExists:
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is taken")

# Does the login: gets the user data, verifies the password (takes the same time for a non exitent user (None passed) and a fake password) and returns the tokens if the validation went okay (if not, 401: I don't know who you are).
@router.post("/login", response_model=TokenPair)
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], repo: Repo, settings: Config):
    """Checks the credentials (raises an exception if the validation failed) and returns both tokens."""
    record = await repo.get_user_record(form.username) # None if the user isn't found.
    # Same answer (and same time) for a user that doesn't exist and for a wrong password.
    if not verify_password(form.password, record["password_hash"] if record else None):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"}) # We use the standard header that goes with 401.
    return await issue_tokens(record["username"], record["role"], repo, settings)

# Returns a new pair of tokens from the previous refresh token, verifying the refresh token provided, deleting it (consumed), making sure the user still exists and repeating the new pair calculation, catching errors caused by unknown users or problems with the tokens.
@router.post("/refresh", response_model=TokenPair)
async def refresh(data: RefreshRequest, repo: Repo, settings: Config):
    """Exchanges a refresh token for a new pair, and the old refresh one stops working (rotation)."""
    try:
        claims = decode_token(data.refresh_token, "refresh", settings)
    except InvalidTokenError:
        raise UNAUTHENTICATED # 401, I don't know who you are.
    if not await repo.consume_refresh_token(claims["jti"]):
        raise UNAUTHENTICATED # 401, I don't know who you are.
    record = await repo.get_user_record(claims["sub"])
    if record is None:
        raise UNAUTHENTICATED # 401, I don't know who you are.
    return await issue_tokens(record["username"], record["role"], repo, settings) # 4. A new pair.

# Logs the user out by verifying the token data (with error handling if the user isn't authenticated) and successfully deleting the refresh token.
@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, repo: Repo, settings: Config):
    """Invalidates the refresh token (the access token still works until it expires, 15 minutes by default)."""
    try:
        claims = decode_token(data.refresh_token, "refresh", settings)
    except InvalidTokenError:
        raise UNAUTHENTICATED
    if not await repo.consume_refresh_token(claims["jti"]):
        raise UNAUTHENTICATED

# Returns the data of the current user.
@router.get("/me", response_model=User)
async def me(user: CurrentUser):
    """Returns the logged in user."""
    return user