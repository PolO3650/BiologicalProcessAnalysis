"""One format for every error of the API: {"detail": "message"}.""" 
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from logging import getLogger
from pymongo.errors import PyMongoError

logger = getLogger("bioprocesses.errors")

# Handles invalid parameter errors, joins the list of problems into a single text and returns the error in the correct format.
async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    texts = []
    # Iterates through all the errors' messages, extracts both the reason and the related fields (-1 extracts the correct field) and builds the error message with them.
    for problem in error.errors():
        texts.append(f"{problem["loc"][-1]}: {problem['msg']}")
    return JSONResponse({"detail": "; ".join(texts)}, status_code=422) # ; is used to separate the errors.

# Handles database errors, logs what happened in detail and notifies the users through a simple message.
async def database_down_error(request: Request, error: PyMongoError) -> JSONResponse:
    logger.error("Database error: %s", type(error).__name__)
    return JSONResponse({"detail": "The database is not available, try again later"}, status_code=503)

# Handles every error that we didn't expect (already logged).
async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Something went wrong, try again later"}, status_code=500)