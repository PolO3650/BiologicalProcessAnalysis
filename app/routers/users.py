"""API endpoints to manage the users."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from app.deps import require_admin, require_self_or_admin
from app.repository import NotFound
from app.routers.common import Limit, Offset, Repo, not_found
from app.schemas import Role, RoleUpdate, SavedAnalysisPage, User, UserPage, UserUpdate
from app.security import hash_password

router = APIRouter(prefix="/users", tags=["users"])

# Builds a paginated list of users (can be of only one role) through the usage of the corresponding repository method. 
@router.get("", response_model=UserPage, dependencies=[Depends(require_admin)])
async def list_users(repo: Repo, limit: Limit = 20, offset: Offset = 0, role: Role | None = None):
    """Returns a paginated user list, a method that allows filtering by role and only administrators can run."""
    items, total = await repo.list_users(limit, offset, role)
    return UserPage(items=items, total=total, limit=limit, offset=offset)

# Obtains the data of a given user (query parameter), raising exceptions for missing usernames: non-admin users will only pass the dependency check with their own username, but admins will be able to check anyone's data. 
@router.get("/{username}", response_model=User, dependencies=[Depends(require_self_or_admin)])
async def get_user(username: str, repo: Repo):
    """Returns profile data: users can only see their own but administrators can see any."""
    record = await repo.get_user_record(username)
    if record is None:
        raise not_found(f"User '{username}'")
    return User(**record)

# Changes the password (hashed, and closes the sessions)or the display name (if there's any changes, if not it returns it unchanged).
@router.put("/{username}", response_model=User, dependencies=[Depends(require_self_or_admin)])
async def update_user(username: str, update: UserUpdate, repo: Repo):
    """Changes the display name and/or the password, changing the latter closes all the sessions."""
    changes = {} # Only change was sent (if it's none there are no changes), and the password goes in always hashed.
    if update.display_name is not None: changes["display_name"] = update.display_name
    if update.password is not None: changes["password_hash"] = hash_password(update.password)
    try:
        if not changes: # If there is nothing to change to change we the profile as it is (we still need to fetch it and deal with possible failures).
            record = await repo.get_user_record(username)
            if record is None: raise NotFound(username)
            return User(**record)
        user = await repo.update_user(username, changes)
    except NotFound: # Deals with missing username errors.
        raise not_found(f"User '{username}'")
    if update.password is not None: await repo.revoke_refresh_tokens(username) # Closes all the sessions.
    return user

# Changes the role of the username in the query parameter (it has to be independent from the other because only admins can change roles unlike what happens with the previous function's updates), and it also stops admins from demoting themselves so there is always at least one admin in the app. 
@router.put("/{username}/role", response_model=User)
async def set_role(username: str, data: RoleUpdate, repo: Repo, admin: Annotated[User, Depends(require_admin)]):
    """Changes the role of a user,something only admins can do, but  never to themselves."""
    if username == admin.username: # The admin parameter is guaranteed to be an admin.
        raise HTTPException(status.HTTP_409_CONFLICT, "You can't demote yourslef: ask another administrator")
    try: # Relies on the repository method to update the user, and catches their exception.
        return await repo.update_user(username, {"role": data.role})
    except NotFound: # Deals with missing users.
        raise not_found(f"User '{username}'")

# Deletes users gracefully (death check in the database) from the query parameter (user is obtarough its token), admins can't delete their own account for the same reason as before, to guarantee that there is always one admin around.
@router.delete("/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(username: str, repo: Repo, user: Annotated[User, Depends(require_self_or_admin)]):
    """Graceful delete: the account is marked as deleted and can't be used any more."""
    if username == user.username and user.role == "admin": # You, as an admin, can't delete yourself, let other admins do it.
        raise HTTPException(status.HTTP_409_CONFLICT, "Administrators can't delete their own account: ask another one")
    try:
        await repo.delete_user(username)
    except NotFound: # Deals with missing users, and below the refresh tokens are generally deleted for all sessions as the account no longer officially exist no mater the device.
        raise not_found(f"User '{username}'")
    await repo.revoke_refresh_tokens(username)

# Fetches a paginated list with the summary of the analysis the user has done (only themselves or admins can see them).
@router.get("/{username}/history", response_model=SavedAnalysisPage, dependencies=[Depends(require_self_or_admin)])
async def user_history(username: str, repo: Repo, limit: Limit = 20, offset: Offset = 0):
    """Obtains a paginated list of the analyses the user has run, from most recent to least, relying on the repository methods (only you or any admin can see your history)."""
    items, total = await repo.list_history(username, limit, offset)
    return SavedAnalysisPage(items=items, total=total, limit=limit, offset=offset)

# Removes an entry from the user's history, taking the Takes user out of the user, date dictionary: the saved result stays for everyone else.
@router.delete("/{username}/history/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_self_or_admin)])
async def delete_from_history(username: str, analysis_id: str, repo: Repo):
    """Removes an analysis from the user's history by deleting the user reference in the analysis data structure."""
    try:
        await repo.remove_from_history(username, analysis_id)
    except NotFound:
        raise not_found(f"Analysis '{analysis_id}'")