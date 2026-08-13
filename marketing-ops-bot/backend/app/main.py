"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import bots as bots_api
from app.api import internal as internal_api
from app.api import proposed_actions as proposed_actions_api
from app.api import runs as runs_api
from app.api import schedules as schedules_api
from app.api import tasks as tasks_api
from app.core.auth import basic_auth_middleware
from app.core.config import get_settings
from app.core.models import HealthResponse

# frontend/dist when running from backend/, or bundled beside the app in the container
_STATIC_CANDIDATES = [
    Path(__file__).resolve().parents[2] / "static",  # backend/app/static (Docker)
    Path(__file__).resolve().parents[3] / "frontend" / "dist",  # monorepo layout
]


def _static_dir() -> Path | None:
    for path in _STATIC_CANDIDATES:
        if path.is_dir() and (path / "index.html").exists():
            return path
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings()
    yield


app = FastAPI(
    title="Marketing Ops Bot",
    description="Task-based marketing automation with human-in-the-loop approvals.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def enforce_basic_auth(request: Request, call_next):
    return await basic_auth_middleware(request, call_next)


app.include_router(bots_api.router)
app.include_router(tasks_api.router)
app.include_router(runs_api.router)
app.include_router(proposed_actions_api.router)
app.include_router(schedules_api.router)
app.include_router(internal_api.router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(env=settings.app_env)


@app.get("/api/ping", tags=["system"])
async def ping() -> dict[str, str]:
    """Authenticated smoke-test endpoint."""
    return {"message": "pong"}


_static = _static_dir()
if _static is not None:
    assets = _static / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/favicon.svg", include_in_schema=False)
    async def favicon() -> FileResponse:
        path = _static / "favicon.svg"
        if path.exists():
            return FileResponse(path)
        raise HTTPException(status_code=404)

    @app.get("/", include_in_schema=False)
    async def spa_index() -> FileResponse:
        return FileResponse(_static / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> FileResponse:
        # Don't steal API / docs / health / internal
        if full_path.startswith(("api/", "internal/", "health", "docs", "openapi.json", "redoc")):
            raise HTTPException(status_code=404)
        candidate = _static / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_static / "index.html")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if isinstance(exc, (HTTPException, StarletteHTTPException)):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=getattr(exc, "headers", None),
        )
    settings = get_settings()
    detail = str(exc) if settings.app_env == "development" else "Internal server error"
    return JSONResponse(status_code=500, content={"detail": detail})
