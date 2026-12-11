"""Geofence + road-class lookup over 20 manually drawn pilot segments."""
from __future__ import annotations

import json
import math
from functools import lru_cache

from ..config import SEGMENTS_PATH

ROAD_CLASS_LABEL = {
    "municipal": "Urban arterial — municipal",
    "nha": "National highway — NHA",
    "cantonment": "Cantonment road",
    "dha": "DHA society road",
    "bahria": "Private society road",
    "provincial": "Provincial road — C&W",
}

UNKNOWN_AUTHORITY = "Unverified — confirm with your local municipal office"


@lru_cache(maxsize=1)
def _segments() -> list[dict]:
    try:
        return json.loads(SEGMENTS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _point_in_polygon(lat: float, lng: float, polygon: list[list[float]]) -> bool:
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        lat_i, lng_i = polygon[i]
        lat_j, lng_j = polygon[j]
        if ((lng_i > lng) != (lng_j > lng)) and (
            lat < (lat_j - lat_i) * (lng - lng_i) / (lng_j - lng_i + 1e-12) + lat_i
        ):
            inside = not inside
        j = i
    return inside


def _distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def lookup(lat: float, lng: float) -> dict:
    segments = _segments()
    matches = []
    for seg in segments:
        if _point_in_polygon(lat, lng, seg.get("polygon", [])):
            cy, cx = seg.get("center", [lat, lng])
            matches.append((_distance_m(lat, lng, cy, cx), seg))

    if matches:
        distance, seg = min(matches, key=lambda pair: pair[0])
        confidence = seg.get("confidence", "low")
        note = "Pilot geofence, approximate boundary. Verify the department before filing."
        if confidence != "high":
            note += " Adjacent jurisdictions may apply."
        return {
            "geofence_id": seg["id"],
            "geofence_name": seg["name"],
            "road_class": seg.get("road_class", "municipal"),
            "road_class_label": ROAD_CLASS_LABEL.get(seg.get("road_class", "municipal"), ""),
            "authority_name": seg.get("authority", UNKNOWN_AUTHORITY),
            "authority_confidence": confidence,
            "verify_note": note,
            "distance_m": round(distance),
            "source": seg.get("source", ""),
            "verified_on": seg.get("verified_on", ""),
        }

    if segments:
        distance, seg = min(
            ((_distance_m(lat, lng, s["center"][0], s["center"][1]), s) for s in segments),
            key=lambda pair: pair[0],
        )
        if distance <= 1200:
            return {
                "geofence_id": None,
                "geofence_name": f"Nearest pilot segment: {seg['name']}",
                "road_class": seg.get("road_class", "municipal"),
                "road_class_label": ROAD_CLASS_LABEL.get(seg.get("road_class", "municipal"), ""),
                "authority_name": seg.get("authority", UNKNOWN_AUTHORITY),
                "authority_confidence": "low",
                "verify_note": (
                    f"No pilot geofence covers this pin. The nearest verified segment is about "
                    f"{round(distance / 100) / 10:.1f} km away; this suggestion is a guess. Confirm locally."
                ),
                "distance_m": round(distance),
                "source": seg.get("source", ""),
                "verified_on": seg.get("verified_on", ""),
            }

    return {
        "geofence_id": None,
        "geofence_name": "No verified pilot segment",
        "road_class": "unknown",
        "road_class_label": "Road class unknown",
        "authority_name": UNKNOWN_AUTHORITY,
        "authority_confidence": "low",
        "verify_note": "No verified pilot segment covers this pin. Confirm the responsible department locally before filing.",
        "distance_m": None,
        "source": "",
        "verified_on": "",
    }
