"""Tiny JSON-file storage. One directory per report, no database."""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import REPORTS_DIR, DATA_DIR

PKT = timezone(timedelta(hours=5))
ID_RE = re.compile(r"^RWP-\d{4}-\d{6}$")
_counter_lock = threading.Lock()


def now() -> datetime:
    return datetime.now(PKT)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def next_report_id() -> str:
    """RWP-2026-000001, incrementing per year in data/counter.json."""
    year = now().year
    counter_path = DATA_DIR / "counter.json"
    with _counter_lock:
        try:
            counters = json.loads(counter_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            counters = {}
        seq = int(counters.get(str(year), 0)) + 1
        counters[str(year)] = seq
        counter_path.write_text(json.dumps(counters, indent=2), encoding="utf-8")
    return f"RWP-{year}-{seq:06d}"


def is_valid_id(report_id: str) -> bool:
    return bool(ID_RE.match(report_id or ""))


def report_dir(report_id: str) -> Path:
    if not is_valid_id(report_id):
        raise ValueError("invalid report id")
    return REPORTS_DIR / report_id


def save_report(report: dict[str, Any]) -> None:
    d = report_dir(report["id"])
    d.mkdir(parents=True, exist_ok=True)
    target = d / "report.json"
    tmp = d / "report.json.tmp"
    tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(target)


def load_report(report_id: str) -> dict[str, Any] | None:
    if not is_valid_id(report_id):
        return None
    path = report_dir(report_id) / "report.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def list_reports(limit: int = 12) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    for d in REPORTS_DIR.iterdir() if REPORTS_DIR.exists() else []:
        if not d.is_dir() or not is_valid_id(d.name):
            continue
        r = load_report(d.name)
        if r:
            reports.append(r)
    reports.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return reports[:limit]


def media_url(report_id: str, rel_path: str) -> str:
    return f"/media/{report_id}/{rel_path.lstrip('/')}"
