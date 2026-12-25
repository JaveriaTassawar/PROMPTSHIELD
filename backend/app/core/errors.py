"""Error responses, aligned with SDS §6.4.

Task 66. SDS §6.4 lists the status codes this API uses:

    200 Request Successful         401 Unauthorized Access
    201 Resource Created           403 Forbidden
    400 Invalid Request            404 Resource Not Found
                                   500 Internal Server Error

THREE THINGS HAD DRIFTED FROM THAT TABLE, AND ARE FIXED HERE:

1. INVALID INPUT WAS 422, NOT 400.

   FastAPI answers a request that fails validation with 422. The SDS
   says 400 "Invalid Request". The handler below keeps FastAPI's body --
   `{"detail": [{loc, msg, type}, ...]}` -- and changes only the status,
   so the frontend's errorMessage(), which reads the body rather than
   the number, works unchanged.

2. AN UNHANDLED EXCEPTION RETURNED PLAIN TEXT WITHOUT CORS HEADERS.

   Starlette's outermost error middleware sits outside CORSMiddleware,
   so a crash reached the browser as a CORS failure. The frontend then
   said "Could not reach the server" -- the wrong thing to tell a user
   about a server that answered. The catch-all below runs INSIDE CORS
   and returns `{"detail": "Internal server error."}`, logging the
   traceback rather than sending it.

3. /docs ADVERTISED 422 ON EVERY ENDPOINT.

   FastAPI adds a 422 response to the OpenAPI schema by itself. After
   (1) that is false, so the schema is rewritten to say 400.

TWO CODES OUTSIDE THE TABLE ARE KEPT ON PURPOSE:

  409 Conflict -- duplicate email on /api/register (Task 51). The
      request is well-formed and fails on existing state; the register
      page tells it apart from a validation error.
  503 Service Unavailable -- the classifier is not loaded (Task 56).
      The analyzer shows "model offline" rather than "something broke".

The SDS table lists the categories, not an exhaustive set, and both are
more precise than any code in it. test_status_codes.py pins this set so
a new code cannot appear without someone deciding it should.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse

logger = logging.getLogger("promptshield.errors")

INTERNAL_ERROR_DETAIL = "Internal server error."

# Every status the API may return. SDS §6.4 plus the two additions
# explained above. test_status_codes.py checks the OpenAPI schema
# against this.
SDS_STATUS_CODES = frozenset({200, 201, 400, 401, 403, 404, 500})
DOCUMENTED_ADDITIONS = frozenset({409, 503})
ALLOWED_STATUS_CODES = SDS_STATUS_CODES | DOCUMENTED_ADDITIONS


async def _validation_error_as_400(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Same body FastAPI sends for a 422, with the SDS's 400.

    Minus `input`, which repeats what was submitted. On the sign-up and
    password forms that is the password, and it has no place in a response
    body that may end up in a log or a screenshot.
    """
    errors = [
        {key: value for key, value in error.items() if key != "input"}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": jsonable_encoder(errors)},
    )


async def _catch_unhandled(request: Request, call_next):
    """Turn any uncaught exception into a JSON 500.

    Registered before CORSMiddleware is added, which places it INSIDE
    CORS -- so the 500 still carries Access-Control-Allow-Origin and the
    browser lets the frontend read it.
    """
    try:
        return await call_next(request)
    except Exception:  # noqa: BLE001 -- the last line of defence
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": INTERNAL_ERROR_DETAIL},
        )


def _openapi_without_422(app: FastAPI):
    """Build the schema once, with every 422 response relabelled 400."""

    def openapi() -> dict:
        if app.openapi_schema:
            return app.openapi_schema

        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
        )
        for operations in schema.get("paths", {}).values():
            for operation in operations.values():
                responses = operation.get("responses", {})
                moved = responses.pop("422", None)
                if moved is not None and "400" not in responses:
                    moved["description"] = "Invalid request"
                    responses["400"] = moved

        app.openapi_schema = schema
        return schema

    return openapi


def install_error_handling(app: FastAPI) -> None:
    """Wire all three fixes into `app`.

    Must be called BEFORE CORSMiddleware is added: Starlette wraps the
    most recently added middleware outermost, so adding the catch-all
    first is what puts it inside CORS.
    """
    app.add_exception_handler(RequestValidationError, _validation_error_as_400)
    app.middleware("http")(_catch_unhandled)
    app.openapi = _openapi_without_422(app)
