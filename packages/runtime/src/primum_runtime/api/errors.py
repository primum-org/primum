"""Error responses: ``{"code", "params"}`` with an HTTP status chosen by code.

Every error the API returns has a code (decision 0009), including FastAPI's own: invalid bodies,
unknown paths and methods. Technical text never includes file paths or stack traces: from 1.4
the API is reachable from the local network.
"""

import logging
from collections.abc import Sequence

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from primum_runtime.api.limits import MAX_JSON_BYTES
from primum_runtime.api.models import ErrorBody, IssueBody, RefusalBody
from primum_runtime.errors import ErrorCode, ErrorParam, PrimumError
from primum_runtime.projects import Refused

log = logging.getLogger(__name__)

_STATUS_BY_CODE = {
    ErrorCode.OUTPUT_UNKNOWN: 404,
    ErrorCode.SEQUENCE_UNKNOWN: 404,
    ErrorCode.VARIABLE_UNKNOWN: 404,
    ErrorCode.EVENT_UNKNOWN: 404,
    ErrorCode.EVENT_NOT_FIREABLE: 409,
    ErrorCode.VARIABLE_VALUE_INVALID: 422,
    ErrorCode.VARIABLE_VALUE_OUT_OF_RANGE: 422,
    ErrorCode.PANIC_ACTIVE: 409,
    # A package the board is given: what is wrong with it is the caller's to fix.
    ErrorCode.PACKAGE_INVALID: 422,
    ErrorCode.PACKAGE_BOARD_UNSUPPORTED: 422,
    ErrorCode.PACKAGE_TIME_ZONE_UNKNOWN: 422,
    ErrorCode.PACKAGE_TOO_LARGE: 413,
    ErrorCode.PACKAGE_NOT_STORED: 404,
    ErrorCode.PACKAGE_NO_PREVIOUS: 409,
    ErrorCode.PACKAGE_FIXED: 409,
    ErrorCode.PROJECT_UNKNOWN: 404,
    # The project is not the one the caller saw: its to read again, then ask again.
    ErrorCode.PROJECT_EXISTS: 409,
    ErrorCode.PROJECT_REVISION_STALE: 409,
    ErrorCode.PROJECT_ARCHIVE_REFUSED: 422,
    ErrorCode.PROJECT_OPERATION_REFUSED: 422,
    ErrorCode.PROJECT_PREVIEW_REFUSED: 422,
    ErrorCode.PROJECT_BUILD_REFUSED: 422,
    ErrorCode.PROJECT_TOO_LARGE: 413,
    ErrorCode.PAIRING_REQUIRED: 401,
    ErrorCode.PAIRING_CODE_WRONG: 403,
    ErrorCode.PAIRING_LOCKED: 429,
    ErrorCode.PAIRING_DEVICE_UNKNOWN: 404,
    ErrorCode.PAIRING_OFF: 409,
    ErrorCode.REQUEST_ORIGIN_REFUSED: 403,
    ErrorCode.ELEMENT_TYPE_UNSUPPORTED: 422,
    ErrorCode.ELEMENT_WIRING_REFUSED: 422,
    ErrorCode.ELEMENT_VARIABLE_UNFIT: 422,
    ErrorCode.ELEMENT_VALUE_UNLIMITED: 422,
    ErrorCode.ELEMENT_ACTIVE_LOW_UNSUPPORTED: 422,
    ErrorCode.EVENT_NOT_LISTENABLE: 422,
    # What the caller asked of an output that it cannot do or take: the caller's to fix.
    ErrorCode.ELEMENT_ACTION_UNKNOWN: 422,
    ErrorCode.ELEMENT_VALUE_UNKNOWN: 422,
    ErrorCode.ELEMENT_VALUE_MISSING: 422,
    ErrorCode.ELEMENT_VALUE_INVALID: 422,
    ErrorCode.ELEMENT_VALUE_OUT_OF_RANGE: 422,
    ErrorCode.TEST_DURATION_OUT_OF_RANGE: 422,
    ErrorCode.REQUEST_INVALID: 422,
    ErrorCode.REQUEST_TOO_LARGE: 413,
    ErrorCode.REQUEST_NOT_FOUND: 404,
    ErrorCode.REQUEST_METHOD_NOT_ALLOWED: 405,
    ErrorCode.HAL_CLOSED: 503,
}
_DEFAULT_STATUS = 500
_CODE_BY_HTTP_STATUS = {
    # What FastAPI answers when it cannot read a body at all (JSON nested past what its
    # reader walks): the caller's mistake, told as every other.
    400: ErrorCode.REQUEST_INVALID,
    413: ErrorCode.REQUEST_TOO_LARGE,
    404: ErrorCode.REQUEST_NOT_FOUND,
    405: ErrorCode.REQUEST_METHOD_NOT_ALLOWED,
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(PrimumError)
    async def primum_error(_request: Request, error: PrimumError) -> JSONResponse:
        # Where the board keeps its files is not for a client, paired or not: it is logged.
        path = error.params.get("path")
        if path is not None:
            log.error("%s: %s (%s)", error.code.value, path, error.params.get("detail", ""))
        return error_response(error.code, ErrorBody.of(error).params)

    @app.exception_handler(Refused)
    async def refused(_request: Request, error: Refused) -> JSONResponse:
        issues = [IssueBody.of(issue) for issue in error.issues]
        body = RefusalBody(code=error.code.value, params={}, issues=issues)
        return JSONResponse(body.model_dump(), status_code=_STATUS_BY_CODE[error.code])

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
        problems = [(_location(item["loc"]), str(item["msg"])) for item in error.errors()]
        return error_response(
            ErrorCode.REQUEST_INVALID,
            {
                "fields": tuple(location for location, _ in problems),
                # Built from the problems only: str(error) names the endpoint's source file.
                "detail": "; ".join(f"{location}: {message}" for location, message in problems),
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> Response:
        code = _CODE_BY_HTTP_STATUS.get(error.status_code)
        if code is None:
            return await http_exception_handler(request, error)
        if code is ErrorCode.REQUEST_TOO_LARGE:
            return error_response(code, {"max_bytes": MAX_JSON_BYTES})
        return error_response(code, {"path": request.url.path})


def error_response(code: ErrorCode, params: dict[str, ErrorParam] | None = None) -> JSONResponse:
    body = ErrorBody(code=code.value, params=params or {})
    return JSONResponse(body.model_dump(), status_code=_STATUS_BY_CODE.get(code, _DEFAULT_STATUS))


def _location(parts: Sequence[object]) -> str:
    """``("body", "on")`` → ``"body.on"``."""
    return ".".join(map(str, parts))
