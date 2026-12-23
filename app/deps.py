"""Dependencies that answer two questions: who is calling, and may they do this?"""
from typing import Annotated
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt import InvalidTokenError
from app.config import Settings, get_settings
from app.repository import MongoRepository, get_repository
from app.schemas import User
from app.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")
UNAUTHENTICATED = HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"})

# First guard: who is calling?
async def get_current_user(request: Request, token: Annotated[str, Depends(oauth2_scheme)],
    repo: Annotated[MongoRepository, Depends(get_repository)], settings: Annotated[Settings, Depends(get_settings)]) -> User:
    """Authentication: 401 unless the request carries a valid access token of an existing user."""
    try:
        claims = decode_token(token, "access", settings)
    except InvalidTokenError:
        raise UNAUTHENTICATED
    record = await repo.get_user_record(claims["sub"])
    if record is None: # The account was deleted after the token was issued.
        raise UNAUTHENTICATED
    request.state.username = record["username"]
    return User(**record) # The role comes from the database, not from the token.

CurrentUser = Annotated[User, Depends(get_current_user)]

# Second guard: is it an admin? can I (current user) do this?
async def require_admin(user: CurrentUser) -> User:
    """Authorization by role: 403 for authenticated users who are not administrators."""
    if user.role != "admin": # Checks if it has the role of admin, and if not it raises 403 (I know who you are but you don't have permission).
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator role required")
    return user

# Third guard: is it their own data? admins can also handle everything.
def require_self_or_admin(username: str, user: CurrentUser) -> User:
    """Authorization by ownership: users reach their own resources, administrators reach all."""
    if user.username != username and user.role != "admin": # Checks if the username is the current one (own data) or the current one is admin, if not raises 403.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only access your own resources")
    return user