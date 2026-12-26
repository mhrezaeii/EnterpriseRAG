import logging
import re
import secrets
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging, request_id_var
from app.core.metrics import record_request, render_metrics
from app.core.health import database_is_ready

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
request_logger = logging.getLogger("app.request")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Enterprise knowledge retrieval with traceable, access-controlled answers.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )
    application.include_router(api_router, prefix="/api/v1")

    @application.middleware("http")
    async def correlate_request(request: Request, call_next):
        supplied_id = request.headers.get("X-Request-ID", "")
        request_id = supplied_id if REQUEST_ID_PATTERN.fullmatch(supplied_id) else str(uuid.uuid4())
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            route = request.scope.get("route")
            route_label = getattr(route, "path", "unmatched")
            record_request(request.method, route_label, status_code, elapsed_ms / 1000)
            request_logger.info(
                "request_completed",
                extra={
                    "method": request.method,
                    "path": route_label,
                    "status_code": status_code,
                    "duration_ms": elapsed_ms,
                },
            )
            request_id_var.reset(token)

    @application.get("/metrics", include_in_schema=False)
    async def metrics_endpoint(request: Request) -> Response:
        if not settings.metrics_enabled:
            raise HTTPException(status_code=404, detail="Not found")
        expected = f"Bearer {settings.metrics_token}"
        supplied = request.headers.get("Authorization", "")
        if not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=401,
                detail="Metrics authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        payload, content_type = render_metrics()
        return Response(content=payload, headers={"Content-Type": content_type})

    @application.get("/health/live", tags=["health"])
    async def liveness() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/health/ready", tags=["health"])
    async def readiness():
        if not await database_is_ready():
            return JSONResponse(status_code=503, content={"status": "not_ready", "dependency": "database"})
        return {"status": "ready"}

    return application


app = create_app()
