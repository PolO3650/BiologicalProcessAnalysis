"""Type definitions shared by the routers: the repository, the pagination variables and the reactome ids (pathways and reactions), and the propagation error function, extracted so they aren't declared multiple times."""
from typing import Annotated
from fastapi import Depends, Path, Query, HTTPException, status
from app.repository import MongoRepository, get_repository
from app.schemas import REACTOME_ID_PATTERN

# The reactome id got added as a type declaration to do parameter verification earlier, in the routes functions.
Repo = Annotated[MongoRepository, Depends(get_repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
StId = Annotated[str, Path(pattern=REACTOME_ID_PATTERN)]
# Minimum amount of steps to consider for the hub ranking.
MinCount = Annotated[int, Query(ge=1, description="Minimum number of steps or pathways, depending on sort_by")]

# Message adapted for the different entities' Not Found errors, and signature adapted for different messages, used as a common method for all the models.
def not_found(element: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{element} not found")