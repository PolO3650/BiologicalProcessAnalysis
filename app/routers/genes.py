"""API endpoints for genes."""
from typing import Annotated
from fastapi import APIRouter, Path
from app.repository import NotFound
from app.schemas import Gene, GenePage, ChromosomeKind, ENSEMBL_GENE_PATTERN
from app.routers.common import Repo, Limit, Offset, not_found

# Adapted for genes.
router = APIRouter(prefix="/genes", tags=["genes"])

# Type definition for the genes' ids.
GeId = Annotated[str, Path(pattern=ENSEMBL_GENE_PATTERN)]

# Fetches data of one gene.
@router.get("/{gene_id}", response_model=Gene)
async def get_gene(gene_id: GeId, repo: Repo):
    """Returns the gene information from the passed ensembl id."""
    try:
        return await repo.get_gene(gene_id)
    except NotFound:
        raise not_found(f"Gene '{gene_id}'")

# Fetches data of all genes, filtering by a specific chromosome location (optional parameters).
@router.get("", response_model=GenePage)
async def list_genes(repo: Repo, limit: Limit = 20, offset: Offset = 0, chromosome: ChromosomeKind | None = None):
    """Returns a paginated list of genes optionally filtering by a specific chromosome location."""
    items, total = await repo.list_genes(limit, offset, chromosome)
    return GenePage(items=items, total=total, limit=limit, offset=offset)