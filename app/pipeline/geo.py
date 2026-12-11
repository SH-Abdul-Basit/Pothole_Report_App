"""Optional reverse geocoding. Best effort, never blocks a report."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request


def reverse_geocode(lat: float, lng: float, timeout: float = 3.5) -> str | None:
    params = urllib.parse.urlencode(
        {"format": "jsonv2", "lat": f"{lat:.7f}", "lon": f"{lng:.7f}", "zoom": 18, "addressdetails": 0}
    )
    url = f"https://nominatim.openstreetmap.org/reverse?{params}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "PotholeReportRawalpindi/0.2 (+https://pothole-report-rawalpindi.fly.dev; low volume)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        return (data.get("display_name") or "").strip() or None
    except Exception:
        return None


def location_text(lat: float, lng: float, provided: str | None) -> str:
    if provided and provided.strip():
        return provided.strip()[:240]
    found = reverse_geocode(lat, lng)
    if found:
        return found[:240]
    return f"Pinned location near Rawalpindi ({lat:.5f}, {lng:.5f})"
