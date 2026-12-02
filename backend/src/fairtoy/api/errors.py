import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .schemas import ErrorResponse

log = logging.getLogger("fairtoy.api")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def not_found(kind: str, id_: str) -> ApiError:
    return ApiError(404, f"{kind.upper()}_NOT_FOUND", f"{kind.capitalize()} {id_} not found")


def responses(*codes: int) -> dict:
    """OpenAPI docs for the error codes a route can actually return."""
    return {code: {"model": ErrorResponse} for code in codes}


def _envelope(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": details}}, status_code=status, headers=headers
    )


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_: Request, e: ApiError):
        return _envelope(e.status, e.code, e.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, e: RequestValidationError):
        return _envelope(422, "VALIDATION_ERROR", "Request is invalid", jsonable_encoder(e.errors()))

    @app.exception_handler(HTTPException)  # unknown routes, wrong methods
    async def http_error(_: Request, e: HTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(e.status_code, f"HTTP_{e.status_code}")
        return _envelope(e.status_code, code, str(e.detail), headers=e.headers)  # keeps e.g. Allow on a 405

    @app.exception_handler(Exception)
    async def internal_error(request: Request, e: Exception):
        # The client gets an id, never internals; the same id is on the log line with the traceback.
        error_id = uuid.uuid4().hex[:12]
        log.error("unhandled error %s on %s %s", error_id, request.method, request.url.path, exc_info=e)
        return _envelope(500, "INTERNAL_ERROR", f"Something went wrong (error id {error_id})", {"error_id": error_id})
