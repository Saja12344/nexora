"""Vercel entry point: serves the FastAPI app as one Python function.

The React app is built to frontend/dist and served by Vercel's CDN; every /api/* request is
rewritten here (see vercel.json). Serverless instances have no persistent disk, so the demo
data lives in SQLite under /tmp and is seeded when an instance starts.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
os.environ.setdefault("NEXORA_DATABASE_URL", "sqlite:////tmp/nexora.db")

from app.main import app, ensure_ready  # noqa: E402

ensure_ready()

__all__ = ["app"]
