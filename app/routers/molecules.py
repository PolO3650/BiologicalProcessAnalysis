"""API endpoints for molecules."""
from typing import Annotated
from fastapi import APIRouter, HTTPException, status, Path
from app.repository import NotFound
from app.schemas import Molecule, MoleculePage, MoleculeKind, MOLECULE_ID_PATTERN
from app.routers.common import Repo, Limit, Offset, not_found

# Adapted for molecules.
router = APIRouter(prefix="/molecules", tags=["molecules"])

# Type definition for the molecules' ids.
MolId = Annotated[str, Path(pattern=MOLECULE_ID_PATTERN)]

# Fetches data of one molecule.
@router.get("/{mol_id}", response_model=Molecule)
async def get_molecule(mol_id: MolId, repo: Repo):
    """Returns the molecule information from the passed molecule id (chebi or uniprot)"""
    try:
        return await repo.get_molecule(mol_id)
    except NotFound:
        raise not_found(f"Molecule '{mol_id}'")

# Fetches data of all molecules, filtering by a specific molecule or a pathway (optional parameters).
@router.get("", response_model=MoleculePage)
async def list_molecules(repo: Repo, limit: Limit = 20, offset: Offset = 0, 
    kind: MoleculeKind | None = None, is_common: bool | None = None):
    """Returns a paginated list of molecules optionally filtering by proteins or other molecules, and if it's common (ATP, water, ...) or not."""
    if kind == "protein" and is_common:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Proteins are never common: either use is_common with small_molecule or protein alone.")
    items, total = await repo.list_molecules(limit, offset, kind, is_common)
    return MoleculePage(items=items, total=total, limit=limit, offset=offset)