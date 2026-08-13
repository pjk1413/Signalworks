"""HTTP Basic Auth middleware for the entire app."""

from __future__ import annotations

import secrets

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.core.config import get_settings

security = HTTPBasic()

# Paths that skip Basic Auth (health for Cloud Run probes; tick uses its own token).
PUBLIC_PATHS = {"/health", "/internal/tick"}


def verify_basic_auth(
    credentials: HTTPBasicCredentials = Depends(security),
) -> str:
    settings = get_settings()
    user_ok = secrets.compare_digest(
        credentials.username.encode("utf-8"),
        settings.basic_auth_username.encode("utf-8"),
    )
    pass_ok = secrets.compare_digest(
        credentials.password.encode("utf-8"),
        settings.basic_auth_password.encode("utf-8"),
    )
    if not (user_ok and pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def _is_public_path(path: str) -> bool:
    if path in PUBLIC_PATHS:
        return True
    # API always requires auth (except listed public paths above).
    if path.startswith("/api/") or path.startswith("/internal/"):
        return False
    # SPA shell + static assets are public; the UI login gate + API auth protect data.
    return True


async def basic_auth_middleware(request: Request, call_next):
    """ASGI-style middleware that enforces Basic Auth on API paths."""
    path = request.url.path
    if _is_public_path(path) or request.method == "OPTIONS":
        return await call_next(request)

    auth = request.headers.get("Authorization")
    if not auth or not auth.startswith("Basic "):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Not authenticated"},
            headers={"WWW-Authenticate": "Basic"},
        )

    import base64

    try:
        encoded = auth.removeprefix("Basic ").strip()
        decoded = base64.b64decode(encoded).decode("utf-8")
        username, _, password = decoded.partition(":")
    except Exception:
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Invalid authorization header"},
            headers={"WWW-Authenticate": "Basic"},
        )

    settings = get_settings()
    user_ok = secrets.compare_digest(
        username.encode("utf-8"),
        settings.basic_auth_username.encode("utf-8"),
    )
    pass_ok = secrets.compare_digest(
        password.encode("utf-8"),
        settings.basic_auth_password.encode("utf-8"),
    )
    if not (user_ok and pass_ok):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Invalid credentials"},
            headers={"WWW-Authenticate": "Basic"},
        )

    return await call_next(request)
