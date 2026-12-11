"""Baseline defect analysis (Pillow only, no OpenCV/numpy).

This is deliberately a *heuristic* baseline, not a trained detector. A bright
circular blob (the Rs 10 coin) calibrates scale; a dark connected blob estimates
the pothole. If no coin is found in any frame, area and cost are withheld — the
annex reports severity only. The UI exposes corrections.

Method summary:
  1. downscale each frame to 640 px wide;
  2. build bright/dark masks with fixed luminance thresholds;
  3. label 4-connected components and filter by size, aspect and fill;
  4. take the roundest bright component as the coin;
  5. take the largest plausible dark component as the pothole;
  6. convert px² to m² using the coin's known diameter, take the median.
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from PIL import Image

from ..config import RATE_CARD_PATH

METHOD = "pil-heuristic-v0.1"
WORK_WIDTH = 640
COIN_BRIGHT_MIN = 158
POTHOLE_DARK_MAX = 82


def _load_scale_reference() -> dict:
    try:
        card = json.loads(RATE_CARD_PATH.read_text(encoding="utf-8"))
        ref = card.get("scale_reference", {})
        return {"name": ref.get("name", "Rs 10 coin"), "diameter_mm": float(ref.get("diameter_mm", 22.5))}
    except Exception:
        return {"name": "Rs 10 coin", "diameter_mm": 22.5}


def _luma(img: Image.Image) -> tuple[bytes, int, int]:
    gray = img.convert("L")
    return gray.tobytes(), gray.width, gray.height


def _mask(luma: bytes, bright: bool, threshold: int) -> bytes:
    if bright:
        table = bytes(1 if v >= threshold else 0 for v in range(256))
    else:
        table = bytes(1 if v <= threshold else 0 for v in range(256))
    return luma.translate(table)


def _components(mask: bytes, w: int, h: int, min_area: int, max_area: int) -> list[dict]:
    """4-connected components. Returns stats for components in the area band."""
    visited = bytearray(len(mask))
    comps: list[dict] = []
    n = len(mask)

    for start in range(n):
        if not mask[start] or visited[start]:
            continue
        stack = [start]
        visited[start] = 1
        area = 0
        minx, maxx = w, -1
        miny, maxy = h, -1
        sumx = 0
        sumy = 0

        while stack:
            idx = stack.pop()
            y = idx // w
            x = idx - y * w
            area += 1
            sumx += x
            sumy += y
            if x < minx:
                minx = x
            if x > maxx:
                maxx = x
            if y < miny:
                miny = y
            if y > maxy:
                maxy = y

            if x:
                j = idx - 1
                if mask[j] and not visited[j]:
                    visited[j] = 1
                    stack.append(j)
            if x + 1 < w:
                j = idx + 1
                if mask[j] and not visited[j]:
                    visited[j] = 1
                    stack.append(j)
            if y:
                j = idx - w
                if mask[j] and not visited[j]:
                    visited[j] = 1
                    stack.append(j)
            if y + 1 < h:
                j = idx + w
                if mask[j] and not visited[j]:
                    visited[j] = 1
                    stack.append(j)

        if area < min_area or area > max_area:
            continue

        bw = maxx - minx + 1
        bh = maxy - miny + 1
        comps.append(
            {
                "area": area,
                "bbox": (minx, miny, bw, bh),
                "width": bw,
                "height": bh,
                "fill": area / float(bw * bh) if bw and bh else 0.0,
                "cx": sumx / area,
                "cy": sumy / area,
            }
        )
    return comps


def _detect_coin(luma: bytes, w: int, h: int) -> dict | None:
    total = w * h
    mask = _mask(luma, bright=True, threshold=COIN_BRIGHT_MIN)
    comps = _components(
        mask, w, h,
        min_area=max(24, int(total * 0.00025)),
        max_area=int(total * 0.03),
    )

    margin_x = max(6, int(w * 0.02))
    margin_y = max(6, int(h * 0.02))
    best = None
    best_score = 0.0
    for c in comps:
        minx, miny, bw, bh = c["bbox"]
        # A coin clipped by the frame is not measurable; ignore edge blobs.
        if minx < margin_x or miny < margin_y:
            continue
        if minx + bw > w - margin_x or miny + bh > h - margin_y:
            continue
        if c["cy"] < h * 0.10:
            continue
        aspect = bw / float(bh)
        if aspect < 0.75 or aspect > 1.35:
            continue
        if c["fill"] < 0.60:
            continue
        radius = math.sqrt(c["area"] / math.pi)
        if radius < 5:
            continue
        # roundness: component area vs the circle enclosing its longest side
        roundness = c["area"] / (math.pi * (max(bw, bh) / 2.0) ** 2)
        if roundness < 0.78:
            continue
        aspect_penalty = min(aspect, 1.0 / aspect)
        score = c["area"] * c["fill"] * roundness * aspect_penalty
        if score > best_score:
            best_score = score
            best = {
                "x": round(c["cx"]),
                "y": round(c["cy"]),
                "r": round(radius, 2),
                "fill": round(c["fill"], 2),
                "roundness": round(roundness, 2),
            }
    if best is None:
        return None
    return best


def _find_pothole(luma: bytes, w: int, h: int) -> dict | None:
    total = w * h
    mask = _mask(luma, bright=False, threshold=POTHOLE_DARK_MAX)
    comps = _components(
        mask, w, h,
        min_area=max(40, int(total * 0.003)),
        max_area=int(total * 0.60),
    )

    best = None
    for c in comps:
        aspect = c["width"] / float(c["height"])
        if aspect < 0.25 or aspect > 4.0:
            continue
        if c["fill"] < 0.35:
            continue
        if best is None or c["area"] > best["area"]:
            best = c

    if best is None:
        return None
    return {
        "area_px": float(best["area"]),
        "bbox": best["bbox"],
        "center": (best["cx"], best["cy"]),
        "fill": float(best["fill"]),
    }


def _severity_from_area(area_m2: float) -> str:
    if area_m2 < 0.10:
        return "low"
    if area_m2 < 0.30:
        return "medium"
    return "high"


def _severity_from_fraction(fraction: float) -> str:
    if fraction < 0.015:
        return "low"
    if fraction < 0.06:
        return "medium"
    return "high"


def analyze_frames(frame_paths: list[Path]) -> dict:
    ref = _load_scale_reference()
    coin_diameter_mm = ref["diameter_mm"]

    coin_frames = 0
    radii: list[float] = []
    frame_areas: list[float] = []
    frame_diameters_cm: list[float] = []
    blob_fractions: list[float] = []
    notes: list[str] = []

    for path in frame_paths:
        try:
            img = Image.open(path)
            img.load()
        except Exception:
            continue
        if img.width > WORK_WIDTH:
            scale = WORK_WIDTH / float(img.width)
            img = img.resize((WORK_WIDTH, max(1, int(round(img.height * scale)))), Image.BILINEAR)
        luma, w, h = _luma(img)

        coin = _detect_coin(luma, w, h)
        if coin:
            coin_frames += 1
            radii.append(float(coin["r"]))

        pothole = _find_pothole(luma, w, h)
        if pothole is None:
            continue

        blob_fractions.append(pothole["area_px"] / float(w * h))

        if not coin:
            continue

        coin_diameter_px = 2.0 * coin["r"]
        if coin_diameter_px <= 0:
            continue
        metres_per_px = (coin_diameter_mm / 1000.0) / coin_diameter_px
        area_m2 = pothole["area_px"] * (metres_per_px ** 2)
        if not (0.001 <= area_m2 <= 50):
            continue
        frame_areas.append(area_m2)
        frame_diameters_cm.append(
            2.0 * math.sqrt(pothole["area_px"] / math.pi) * metres_per_px * 100.0
        )

    coin_detected = coin_frames > 0 and bool(frame_areas)
    detected = bool(blob_fractions)

    if frame_areas:
        area_m2 = float(statistics.median(frame_areas))
        spread = (max(frame_areas) - min(frame_areas)) / area_m2 if area_m2 else 1.0
        severity = _severity_from_area(area_m2)
        equivalent_diameter_cm = float(statistics.median(frame_diameters_cm))
    else:
        area_m2 = None
        spread = None
        fraction = float(statistics.median(blob_fractions)) if blob_fractions else 0.0
        severity = _severity_from_fraction(fraction) if detected else "unknown"
        equivalent_diameter_cm = None

    if coin_detected and len(frame_areas) >= 2 and spread is not None and spread <= 0.35:
        confidence = "medium"
        confidence_note = "coin-calibrated area; model uncalibrated"
    elif coin_detected:
        confidence = "low"
        confidence_note = "coin found, but frame-to-frame area varies; uncalibrated"
    else:
        confidence = "low"
        confidence_note = "no coin detected — area and cost not estimated"

    if coin_detected and len(radii) >= 2:
        mean_r = sum(radii) / len(radii)
        radius_spread = (max(radii) - min(radii)) / mean_r if mean_r else 1.0
        angle_ok = radius_spread <= 0.18
    elif coin_detected:
        angle_ok = True
    else:
        angle_ok = None

    if not coin_detected:
        notes.append(
            "Scale reference not detected. Place a Rs 10 coin flat beside the hole, "
            "film top-down, and retry for a cost estimate."
        )
    if not detected:
        notes.append(
            "No pothole-like dark area was detected. Refilm closer to the hole, "
            "avoid deep shadow, and check that the defect is in frame."
        )
    if angle_ok is False:
        notes.append("Coin appears foreshortened across frames — the camera may not have been perpendicular.")
    if spread is not None and spread > 0.5:
        notes.append("Pothole area changed a lot between frames; treat the measurement as indicative only.")
    if len(frame_areas) < 2:
        notes.append("Fewer than two calibrated frames; confidence is low.")

    return {
        "type": "pothole",
        "detected": detected,
        "severity": severity,
        "area_m2": round(area_m2, 3) if area_m2 is not None else None,
        "depth_cm": 8,
        "depth_basis": "assumed, not measured",
        "reference": ref["name"],
        "reference_diameter_mm": coin_diameter_mm,
        "coin_detected": coin_detected,
        "angle_ok": angle_ok,
        "confidence": confidence,
        "confidence_note": confidence_note,
        "method": METHOD,
        "frames_analyzed": len(frame_paths),
        "frames_with_coin": coin_frames,
        "frames_with_area": len(frame_areas),
        "area_spread_pct": round(spread * 100) if spread is not None else None,
        "equivalent_diameter_cm": round(equivalent_diameter_cm, 1) if equivalent_diameter_cm else None,
        "notes": notes,
    }
