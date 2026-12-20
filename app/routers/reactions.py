"""API endpoints for reactions."""
from typing import Annotated
from fastapi import APIRouter, Query
from app.repository import NotFound
from app.schemas import Reaction, ReactionPage, MOLECULE_ID_PATTERN, REACTOME_ID_PATTERN
from app.routers.common import Repo, Limit, Offset, StId, not_found

# Adapted for reactions.
router = APIRouter(prefix="/reactions", tags=["reactions"])

# Type definitions for query parameters (optional): reactions of specific pathways or with specific molecules.
PathwayFilter = Annotated[str | None, Query(pattern=REACTOME_ID_PATTERN)]
MoleculeFilter = Annotated[str | None, Query(pattern=MOLECULE_ID_PATTERN)]

# Fetches data of one reaction.
@router.get("/{st_id}", response_model=Reaction)
async def get_reaction(st_id: StId, repo: Repo):
    """Returns the reaction information from the passed reactome id"""
    try:
        return await repo.get_reaction(st_id)
    except NotFound:
        raise not_found(f"Reaction '{st_id}'")

# Fetches data of all reactions, filtering by a specific molecule or a pathway (optional parameters).
@router.get("", response_model=ReactionPage)
async def list_reactions(repo: Repo, limit: Limit = 20, offset: Offset = 0, 
    pathway_id: PathwayFilter = None, mol_id: MoleculeFilter = None):
    """Returns a paginated list of reactions optionally filtering by a specific pathway or molecule."""
    try:
        items, total = await repo.list_reactions(limit, offset, pathway_id, mol_id)
    except NotFound as error:
        raise not_found(str(error))
    return ReactionPage(items=items, total=total, limit=limit, offset=offset)