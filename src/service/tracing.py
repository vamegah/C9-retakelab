"""Request-id assignment for logs, error envelopes, and the ``X-Request-Id`` header."""

import logging
import time
import uuid
from typing import Final

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.service.logging_config import dataset_id_var, log_event, request_id_var

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER: Final = "X-Request-Id"
REQUEST_ID_SCOPE_KEY: Final = "retakelab.request_id"


def new_request_id() -> str:
    return uuid.uuid4().hex


def request_id_from_scope(scope: Scope) -> str:
    """Return the id assigned to this request, assigning one if none exists yet."""
    request_id = scope.get(REQUEST_ID_SCOPE_KEY)
    if not isinstance(request_id, str):
        request_id = new_request_id()
        scope[REQUEST_ID_SCOPE_KEY] = request_id
    return request_id


class RequestIdMiddleware:
    """Pure ASGI middleware: one server-generated id per HTTP request.

    Client-supplied ids are ignored so that log lines cannot be forged.
    """

    def __init__(self, app: ASGIApp, *, dataset_id: str | None = None) -> None:
        self._app = app
        self._dataset_id = dataset_id

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        request_id = request_id_from_scope(scope)
        request_token = request_id_var.set(request_id)
        dataset_token = dataset_id_var.set(self._dataset_id)
        started = time.perf_counter()
        status = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self._app(scope, receive, send_with_request_id)
        finally:
            log_event(
                logger,
                logging.INFO,
                "request_completed",
                method=scope["method"],
                path=scope["path"],
                status=status,
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
            )
            request_id_var.reset(request_token)
            dataset_id_var.reset(dataset_token)
