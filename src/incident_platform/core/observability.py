import json
import logging
import re
import time
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Histogram,
    generate_latest,
)
from starlette.datastructures import Headers, MutableHeaders

request_id_context: ContextVar[str] = ContextVar(
    "request_id",
    default="-",
)

logger = logging.getLogger("incident_platform.http")

metrics_router = APIRouter()

HTTP_REQUESTS = Counter(
    "incident_http_requests_total",
    "Total HTTP requests",
    ["method", "route", "status"],
)

HTTP_DURATION = Histogram(
    "incident_http_request_duration_seconds",
    "HTTP request duration",
    ["method", "route"],
)

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

ALLOWED_METHODS = {
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
    "HEAD",
    "OPTIONS",
}


class JsonFormatter(logging.Formatter):
    def format(self, record):

        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(
                record,
                "request_id",
                request_id_context.get(),
            ),
        }

        for field in (
            "http_method",
            "http_route",
            "status_code",
            "duration_ms",
        ):
            if hasattr(record, field):
                payload[field] = getattr(record, field)

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


def configure_logging():

    app_logger = logging.getLogger("incident_platform")

    app_logger.setLevel(logging.INFO)

    if not any(getattr(handler, "incident_json_handler", False) for handler in app_logger.handlers):
        handler = logging.StreamHandler()

        handler.incident_json_handler = True

        handler.setFormatter(JsonFormatter())

        app_logger.addHandler(handler)

    app_logger.propagate = False


class ObservabilityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)

        incoming_id = headers.get("X-Request-ID", "")

        request_id = incoming_id if REQUEST_ID_PATTERN.fullmatch(incoming_id) else str(uuid4())

        scope.setdefault("state", {})["request_id"] = request_id

        context_token = request_id_context.set(request_id)

        start_time = time.perf_counter()

        status_code = 500

        method = scope["method"]

        if method not in ALLOWED_METHODS:
            method = "OTHER"

        async def send_wrapper(message):

            nonlocal status_code

            if message["type"] == "http.response.start":
                status_code = message["status"]

                response_headers = MutableHeaders(scope=message)

                response_headers["X-Request-ID"] = request_id

            await send(message)

        try:
            await self.app(
                scope,
                receive,
                send_wrapper,
            )

        finally:
            duration = time.perf_counter() - start_time

            route = getattr(
                scope.get("route"),
                "path",
                "unmatched",
            )

            if scope["path"] != "/metrics":
                HTTP_REQUESTS.labels(
                    method=method,
                    route=route,
                    status=str(status_code),
                ).inc()

                HTTP_DURATION.labels(
                    method=method,
                    route=route,
                ).observe(duration)

                logger.info(
                    "HTTP request completed",
                    extra={
                        "request_id": request_id,
                        "http_method": method,
                        "http_route": route,
                        "status_code": status_code,
                        "duration_ms": round(
                            duration * 1000,
                            2,
                        ),
                    },
                )

            request_id_context.reset(context_token)


@metrics_router.get(
    "/metrics",
    include_in_schema=False,
)
async def metrics():

    return Response(
        content=generate_latest(),
        headers={
            "Content-Type": CONTENT_TYPE_LATEST,
        },
    )
