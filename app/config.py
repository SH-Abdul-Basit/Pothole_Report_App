"""Paths and constants for the Road Report prototype."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"
# Fly.io mounts the persistent volume at /data and sets this variable. Locally
# the app keeps using ./data so the existing prototype workflow is unchanged.
DATA_DIR = Path(os.environ.get("ROADREPORT_DATA_DIR", BASE_DIR / "data")).expanduser()
REPORTS_DIR = DATA_DIR / "reports"
TMP_DIR = DATA_DIR / "tmp"
SEGMENTS_PATH = APP_DIR / "data" / "segments.json"
RATE_CARD_PATH = APP_DIR / "data" / "rate_card.json"

APP_NAME = "Road Report"
APP_VERSION = "0.2.0"
TEMPLATE_VERSION = "annex v0.2"

MAX_UPLOAD_MB = 60
FRAME_KEEP = 4
FRAME_MAX_WIDTH = 1280
VIDEO_MAX_SECONDS = 45

for _p in (DATA_DIR, REPORTS_DIR, TMP_DIR):
    _p.mkdir(parents=True, exist_ok=True)
