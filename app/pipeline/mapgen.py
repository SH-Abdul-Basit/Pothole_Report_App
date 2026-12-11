"""Generate a small location map for the annex.

Tries OpenStreetMap raster tiles (cached, low volume). Falls back to an
honest schematic SVG if the network is unavailable.
"""
from __future__ import annotations

import math
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..config import DATA_DIR

TILE_CACHE = DATA_DIR / "tiles"
TILE_CACHE.mkdir(parents=True, exist_ok=True)
ZOOM = 16
COLS, ROWS = 3, 3
TILE = 256
CROP_W, CROP_H = 720, 460
UA = "PotholeReportRawalpindi/0.2 (+https://pothole-report-rawalpindi.fly.dev; low volume)"


def _tile_xy(lat: float, lng: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    xt = (lng + 180.0) / 360.0 * n
    lat_rad = math.radians(lat)
    yt = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n
    return xt, yt


def _fetch_tile(z: int, x: int, y: int) -> Image.Image:
    cache = TILE_CACHE / f"{z}_{x}_{y}.png"
    if cache.exists():
        return Image.open(cache).convert("RGB")
    req = urllib.request.Request(
        f"https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        headers={"User-Agent": UA},
    )
    with urllib.request.urlopen(req, timeout=3.5) as resp:
        raw = resp.read()
    cache.write_bytes(raw)
    return Image.open(BytesIO(raw)).convert("RGB")


def _pin(img: Image.Image, x: int, y: int) -> None:
    draw = ImageDraw.Draw(img)
    draw.ellipse((x - 12, y - 36, x + 12, y - 12), fill=(22, 36, 61), outline=(255, 255, 255), width=2)
    draw.polygon([(x - 7, y - 20), (x + 7, y - 20), (x, y + 2)], fill=(22, 36, 61))
    draw.ellipse((x - 3, y - 27, x + 3, y - 21), fill=(255, 255, 255))


def _try_osm(lat: float, lng: float) -> Image.Image | None:
    xt, yt = _tile_xy(lat, lng, ZOOM)
    cx, cy = int(xt), int(yt)
    futures = {}
    with ThreadPoolExecutor(max_workers=COLS * ROWS) as pool:
        for dx in range(-(COLS // 2), COLS // 2 + 1):
            for dy in range(-(ROWS // 2), ROWS // 2 + 1):
                futures[pool.submit(_fetch_tile, ZOOM, cx + dx, cy + dy)] = (dx, dy)
        tiles: dict[tuple[int, int], Image.Image] = {}
        try:
            for fut in as_completed(futures, timeout=6.0):
                tiles[futures[fut]] = fut.result()
        except Exception:
            return None
        if len(tiles) != COLS * ROWS:
            return None

    canvas = Image.new("RGB", (COLS * TILE, ROWS * TILE), (235, 238, 241))
    for (dx, dy), tile in tiles.items():
        canvas.paste(tile, ((dx + COLS // 2) * TILE, (dy + ROWS // 2) * TILE))

    px = int((xt - cx + COLS // 2) * TILE)
    py = int((yt - cy + ROWS // 2) * TILE)

    left = max(0, min(canvas.width - CROP_W, px - CROP_W // 2))
    top = max(0, min(canvas.height - CROP_H, py - CROP_H // 2))
    crop = canvas.crop((left, top, left + CROP_W, top + CROP_H)).convert("RGB")

    _pin(crop, px - left, py - top)
    draw = ImageDraw.Draw(crop)
    draw.rectangle((0, crop.height - 18, 210, crop.height), fill=(255, 255, 255))
    draw.text((4, crop.height - 15), "© OpenStreetMap contributors", fill=(60, 70, 82), font=ImageFont.load_default())
    return crop


def _schematic(lat: float, lng: float, path: Path) -> None:
    """Fallback map: a clear, labelled schematic. Not a real map."""
    w, h = CROP_W, CROP_H
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        '<rect width="100%" height="100%" fill="#eef1f4"/>',
    ]
    for x in range(0, w, 40):
        parts.append(f'<line x1="{x}" y1="0" x2="{x}" y2="{h}" stroke="#e3e8ee" stroke-width="1"/>')
    for y in range(0, h, 40):
        parts.append(f'<line x1="0" y1="{y}" x2="{w}" y2="{y}" stroke="#e3e8ee" stroke-width="1"/>')
    parts += [
        '<rect x="0" y="170" width="720" height="76" fill="#dfe5eb"/>',
        '<line x1="0" y1="208" x2="720" y2="208" stroke="#ffffff" stroke-width="3" stroke-dasharray="18 14"/>',
        '<rect x="250" y="0" width="64" height="460" fill="#e6ebf0"/>',
        '<text x="12" y="196" font-family="Liberation Sans, sans-serif" font-size="13" fill="#5b6b7c">Unnamed road</text>',
    ]
    px, py = w // 2, h // 2 - 20
    parts += [
        f'<circle cx="{px}" cy="{py - 10}" r="11" fill="#16243d" stroke="#ffffff" stroke-width="2"/>',
        f'<path d="M {px-6} {py-2} L {px+6} {py-2} L {px} {py+14} Z" fill="#16243d"/>',
        f'<circle cx="{px}" cy="{py - 10}" r="3" fill="#ffffff"/>',
        f'<text x="{px+18}" y="{py-4}" font-family="Liberation Sans, sans-serif" font-size="12" fill="#16243d">{lat:.5f}, {lng:.5f}</text>',
        '<rect x="8" y="430" width="250" height="22" fill="#ffffff" opacity="0.9"/>',
        '<text x="14" y="445" font-family="Liberation Sans, sans-serif" font-size="11" fill="#6b7785">Schematic only — not to scale, no street data</text>',
        '<line x1="600" y1="436" x2="690" y2="436" stroke="#16243d" stroke-width="3"/>',
        '<text x="612" y="428" font-family="Liberation Sans, sans-serif" font-size="10" fill="#5b6b7c">~200 m</text>',
        '</svg>',
    ]
    path.write_text("".join(parts), encoding="utf-8")


def generate_map(lat: float, lng: float, out_dir: Path) -> str:
    """Return the filename of the generated map (map.jpg or map.svg)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        img = _try_osm(lat, lng)
        if img is not None:
            img.save(out_dir / "map.jpg", "JPEG", quality=86)
            return "map.jpg"
    except Exception:
        pass
    _schematic(lat, lng, out_dir / "map.svg")
    return "map.svg"
