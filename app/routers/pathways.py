"""API endpoints for pathways."""
from fastapi import APIRouter
from app.repository import NotFound
from app.schemas import Pathway, PathwayPage, CategoryList
from app.routers.common import Repo, Limit, Offset, StId, not_found

# A second router added for categories at it is related to the pathways but it isn't nested in them, and the first gone got adapted for pathways.
router = APIRouter(prefix="/pathways", tags=["pathways"])
categories_router = APIRouter(prefix="/categories", tags=["pathways"])

# Fetches data of one pathway.
@router.get("/{st_id}", response_model=Pathway)
async def get_pathway(st_id: StId, repo: Repo):
    """Returns the pathway information from the passed reactome id."""
    try:
        return await repo.get_pathway(st_id)
    except NotFound:
        raise not_found(f"Pathway '{st_id}'")

# Fetches data of all pathways, filtering by an optional category parameter.
@router.get("", response_model=PathwayPage)
async def list_pathways(repo: Repo, limit: Limit = 20, offset: Offset = 0, category: str | None = None):
    """Returns a paginated list of pathways optionally filtering by category."""
    items, total = await repo.list_pathways(limit, offset, category)
    return PathwayPage(items=items, total=total, limit=limit, offset=offset)

# Fetches the list of categories that classify the pathways.
@categories_router.get("", response_model=CategoryList)
async def list_categories(repo: Repo):
    """Returns the list of all the possible categories."""
    return CategoryList(items=await repo.list_categories())