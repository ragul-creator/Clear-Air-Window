"""API Gateway HTTP API v2 -> existing FastAPI application (historical replay only)."""
import sys
from pathlib import Path

from mangum import Mangum

# The staging script preserves backend/app and the repository-relative config.
sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
from app.main import app  # noqa: E402

handler = Mangum(app, lifespan="off")
