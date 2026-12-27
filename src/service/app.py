"""FastAPI host for the Foundation phase and approved FR-34 filter contract.

Exposes ``GET /readyz`` and the approved ``POST /segments/filter`` route. The
interactive docs and ``/openapi.json`` routes remain disabled until FR-14.
"""

import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.adapter.segments import load_competition_segments
from src.core.errors import NotConfigured, NotFoundError, RetakeLabError, ValidationError
from src.core.filters import filter_competition_segments
from src.service.config import Settings
from src.service.logging_config import log_event
from src.service.readiness import Readiness, evaluate_readiness
from src.service.segments import SegmentFilterRequest, SegmentFilterResponse
from src.service.tracing import REQUEST_ID_HEADER, RequestIdMiddleware, request_id_from_scope

logger = logging.getLogger(__name__)

NOT_READY_STATUS = 503


class ReadyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ready"]
    checks: dict[str, str]
    dataset_id: str
    dataset_sha256: str
    schema_version: str
    synthetic: bool


class ErrorResponse(BaseModel):
    """The NFR-5 / FR-15 error envelope."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    request_id: str
    remediation: str


def _dataset_id(request: Request) -> str | None:
    settings = getattr(request.app.state, "settings", None)
    return settings.dataset_id if isinstance(settings, Settings) else None


def _error_response(
    request: Request,
    error: RetakeLabError,
    status_code: int,
    *,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request_id = request_id_from_scope(request.scope)
    log_event(
        logger,
        logging.ERROR if status_code >= 500 else logging.WARNING,
        "request_failed",
        request_id=request_id,
        dataset_id=_dataset_id(request),
        code=error.code,
        status=status_code,
        reason=error.message,
    )
    return JSONResponse(
        status_code=status_code,
        content=dict(error.envelope(request_id)),
        headers={**(headers or {}), REQUEST_ID_HEADER: request_id},
    )


async def _handle_retakelab_error(request: Request, exc: Exception) -> JSONResponse:
    error = exc if isinstance(exc, RetakeLabError) else RetakeLabError("Unexpected internal error.")
    return _error_response(request, error, error.http_status)


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    status_code = exc.status_code if isinstance(exc, StarletteHTTPException) else 500
    error: RetakeLabError
    if status_code == 404:
        error = NotFoundError(
            f"No route matches {request.method} {request.url.path}.",
            remediation="Use an endpoint that this service exposes.",
        )
    elif status_code < 500:
        detail = exc.detail if isinstance(exc, StarletteHTTPException) else "Request rejected."
        error = ValidationError(str(detail))
    else:
        error = RetakeLabError("Unexpected internal error.")
    # Standard headers set by the framework, such as Allow on 405, are kept.
    headers = exc.headers if isinstance(exc, StarletteHTTPException) else None
    return _error_response(request, error, status_code, headers=headers)


async def _handle_request_validation(request: Request, exc: Exception) -> JSONResponse:
    fields = []
    if isinstance(exc, RequestValidationError):
        fields = [
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in exc.errors()
        ]
    error = ValidationError("; ".join(fields) or "Request validation failed.")
    return _error_response(request, error, error.http_status)


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "unhandled_exception",
        exc_info=exc,
        extra={
            "request_id": request_id_from_scope(request.scope),
            "dataset_id": _dataset_id(request),
            "fields": {},
        },
    )
    error = RetakeLabError("Unexpected internal error.")
    return _error_response(request, error, error.http_status)


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.readiness = evaluate_readiness(settings)
        yield

    app = FastAPI(
        title="C9 RetakeLab",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
        # FastAPI's built-in OpenTelemetry is switched off: the service logs through
        # NFR-3 JSON lines, and auto_configure=False prevents any exporter (and so any
        # outbound network call) from being enabled through the environment.
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
    )
    app.state.settings = settings
    app.add_middleware(RequestIdMiddleware, dataset_id=settings.dataset_id)
    app.add_exception_handler(RetakeLabError, _handle_retakelab_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_request_validation)
    app.add_exception_handler(Exception, _handle_unexpected)

    @app.get(
        "/readyz",
        response_model=ReadyResponse,
        responses={NOT_READY_STATUS: {"model": ErrorResponse}},
    )
    def readyz(request: Request) -> ReadyResponse | JSONResponse:
        readiness: Readiness = request.app.state.readiness
        if readiness.error is not None or readiness.dataset is None:
            error = readiness.error or RetakeLabError("Readiness has not been evaluated.")
            return _error_response(request, error, NOT_READY_STATUS)
        return ReadyResponse(
            status="ready",
            checks=readiness.checks,
            dataset_id=readiness.dataset.dataset_id,
            dataset_sha256=readiness.dataset.sha256,
            schema_version=readiness.dataset.schema_version,
            synthetic=readiness.dataset.synthetic,
        )

    @app.post("/segments/filter", response_model=SegmentFilterResponse)
    def filter_segments(payload: SegmentFilterRequest, request: Request) -> SegmentFilterResponse:
        data_dir = settings.stl_data_dir
        if data_dir is None:
            raise NotConfigured(
                "stl_data_dir: STL_DATA_DIR is required for competition filters",
                remediation="Configure STL_DATA_DIR to the external GRID starter repository.",
            )
        source_segments = load_competition_segments(data_dir)
        result = filter_competition_segments(source_segments, payload.filters)
        return SegmentFilterResponse.from_result(result)

    return app
