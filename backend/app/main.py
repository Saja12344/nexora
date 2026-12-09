"""NEXORA API entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Base, SessionLocal, engine
from .routers import ai_routes, auth_routes, team_routes
from .seed import seed

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nexora")

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def ensure_ready() -> None:
    """Create tables and seed the demo team if empty. Safe to call more than once.

    Called from the lifespan hook, and directly by serverless entry points (Vercel), which may
    not run lifespan events.
    """
    Base.metadata.create_all(engine)
    if settings.seed_on_startup:
        with SessionLocal() as db:
            if seed(db):
                log.info("Seeded fictional demo team")


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_ready()
    log.info("AI mode: %s", f"live ({settings.ai_provider}: {settings.ai_model})" if settings.ai_live
             else "demo (no AI provider key set)")
    yield


app = FastAPI(title="NEXORA — Team Task Tracker API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])

for r in (auth_routes, team_routes, ai_routes):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "ai_mode": "live" if settings.ai_live else "demo"}


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):  # pragma: no cover - safety net
    log.exception("Unhandled error: %s", exc)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


# Serve the built frontend (single-process deployment) when it exists.
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file() and FRONTEND_DIST in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
