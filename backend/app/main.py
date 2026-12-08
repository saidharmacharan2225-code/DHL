import asyncio
import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import analytics, auth, exceptions, network, shipments, system
from app.bootstrap import bootstrap
from app.core.config import get_settings
from app.core.events import bus
from app.core.logging import configure_logging, request_id_var
from app.core.metrics import metrics

logger = logging.getLogger("sentinel")


_startup_lock = threading.Lock()
_started = False
UNTICKED_PATHS = ("/api/health", "/api/metrics", "/api/stream")


def startup() -> None:
    """Migrate, seed, load the model and fill the live world. Safe to call more than once."""
    global _started
    with _startup_lock:
        if _started:
            return
        settings = get_settings()
        configure_logging(settings.log_level)
        bootstrap()
        if settings.sim_enabled:
            from app.db.session import SessionLocal
            from app.sim.engine import Engine, warm_start

            with SessionLocal() as db:
                warm_start(db, Engine(settings.random_seed + 2))
        _started = True
        logger.info("startup complete", extra={"extra_fields": {
            "env": settings.app_env, "sim": settings.sim_enabled, "sim_mode": settings.sim_mode}})


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    bus.bind_loop(asyncio.get_running_loop())
    await asyncio.to_thread(startup)
    stop = asyncio.Event()
    task = None
    if settings.sim_enabled and settings.sim_mode == "loop":
        from app.sim.engine import run_engine

        task = asyncio.create_task(run_engine(stop))
    yield
    stop.set()
    if task:
        await task


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Sentinel Control Tower API",
        version="1.0.0",
        description="Predictive shipment exception management. All operational data served by this API is SIMULATED.",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url="/api/redoc",
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        if not _started:  # hosts that skip the ASGI lifespan (serverless) start up on first request
            await asyncio.to_thread(startup)
        bus.bind_loop(asyncio.get_running_loop())
        if (settings.sim_enabled and settings.sim_mode == "on_demand" and request.url.path.startswith("/api/")
                and not request.url.path.startswith(UNTICKED_PATHS)):
            from app.sim.ondemand import ticker

            await asyncio.to_thread(ticker.maybe_tick)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        metrics.inc("http_requests_total", method=request.method, path=path, status=response.status_code)
        metrics.observe("http_request_duration", elapsed)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if response.status_code >= 500:
            logger.error("request failed", extra={"extra_fields": {"path": path, "status": response.status_code}})
        return response

    def _err(status: int, code: str, message, request: Request) -> JSONResponse:
        return JSONResponse(status_code=status, content={"error": {"code": code, "message": message,
                                                                   "request_id": request_id_var.get()}})

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        resp = _err(exc.status_code, f"http_{exc.status_code}", exc.detail, request)
        if exc.headers:
            resp.headers.update(exc.headers)
        return resp

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return _err(422, "validation_error", details, request)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        logger.exception("unhandled error")
        return _err(500, "internal_error", "Something went wrong. The error was logged.", request)

    for r in (auth.router, shipments.router, exceptions.router, network.router, analytics.router, system.router):
        app.include_router(r, prefix="/api")
    return app


app = create_app()
