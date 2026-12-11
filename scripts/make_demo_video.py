#!/usr/bin/env python3
"""Create a synthetic pothole clip for testing the pipeline.

Draws a top-down-ish road scene: asphalt, a dark pothole, and a Rs 10 coin
for scale. The geometry is not a real measurement — it only exercises the
frame extraction and coin-calibration path.

Usage:  .venv/bin/python scripts/make_demo_video.py
Output: data/demo/pothole-demo.mp4
"""
from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "demo"
OUT.mkdir(parents=True, exist_ok=True)

W, H = 1280, 720
random.seed(42)


def asphalt() -> Image.Image:
    img = Image.new("RGB", (W, H), (112, 114, 112))
    px = img.load()
    for y in range(H):
        for x in range(W):
            n = random.randint(-14, 14)
            px[x, y] = (max(0, 112 + n), max(0, 113 + n), max(0, 111 + n))
    # faint aggregate
    d = ImageDraw.Draw(img)
    for _ in range(2200):
        x, y = random.randint(0, W - 1), random.randint(0, H - 1)
        g = random.randint(80, 150)
        d.point((x, y), fill=(g, g, g))
    return img.filter(ImageFilter.GaussianBlur(0.4))


def draw_scene() -> Image.Image:
    img = asphalt()
    d = ImageDraw.Draw(img)

    # lane edge, right side
    for y in range(0, H, 70):
        d.rectangle((1150, y, 1174, y + 38), fill=(224, 224, 214))

    # pothole: irregular dark polygon inside an ellipse
    cx, cy = 560, 400
    rx, ry = 500, 300
    pts = []
    for k in range(48):
        a = 2 * math.pi * k / 48
        jitter = 1.0 + random.uniform(-0.06, 0.06)
        pts.append((cx + rx * jitter * math.cos(a), cy + ry * jitter * math.sin(a)))
    d.polygon(pts, fill=(38, 38, 36))
    # inner depth
    inner = []
    for k in range(40):
        a = 2 * math.pi * k / 40
        jitter = 1.0 + random.uniform(-0.08, 0.08)
        inner.append((cx + rx * 0.72 * jitter * math.cos(a), cy + ry * 0.70 * jitter * math.sin(a)))
    d.polygon(inner, fill=(24, 24, 23))
    # loose edge stones
    for _ in range(90):
        a = random.uniform(0, 2 * math.pi)
        rr = random.uniform(0.95, 1.12)
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        s = random.randint(1, 4)
        g = random.randint(55, 85)
        d.ellipse((x - s, y - s, x + s, y + s), fill=(g, g, g - 2))

    # coin: bright silver disc with a dark rim and a "10"
    coin_x, coin_y, coin_r = 1090, 470, 15
    d.ellipse(
        (coin_x - coin_r - 2, coin_y - coin_r - 2, coin_x + coin_r + 2, coin_y + coin_r + 2),
        fill=(70, 70, 72),
    )
    d.ellipse(
        (coin_x - coin_r, coin_y - coin_r, coin_x + coin_r, coin_y + coin_r),
        fill=(198, 200, 202),
    )
    d.ellipse(
        (coin_x - coin_r + 3, coin_y - coin_r + 3, coin_x + coin_r - 3, coin_y + coin_r - 3),
        fill=(172, 176, 180),
    )
    d.text((coin_x - 6, coin_y - 5), "10", fill=(60, 62, 64))

    # a little dry debris near the edge
    for _ in range(200):
        x = random.randint(20, W - 20)
        y = random.randint(20, H - 20)
        if (x - cx) ** 2 / (rx ** 2) + (y - cy) ** 2 / (ry ** 2) < 1.15:
            continue
        g = random.randint(120, 160)
        d.point((x, y), fill=(g, g - 2, g - 6))

    return img.filter(ImageFilter.GaussianBlur(0.6))


def main() -> None:
    scene = draw_scene()
    still = OUT / "scene.png"
    scene.save(still)

    # Short camera drift so the four kept frames are not identical.
    frames_dir = OUT / "_frames"
    frames_dir.mkdir(exist_ok=True)
    fps = 12
    seconds = 6
    for i in range(fps * seconds):
        t = i / fps
        scale = 1.0 + 0.015 * (i / (fps * seconds - 1))
        w, h = int(round(W * scale)), int(round(H * scale))
        frame = scene.resize((w, h), Image.LANCZOS)
        dx = int(round(5 * math.sin(t * 1.1)))
        dy = int(round(4 * math.cos(t * 0.8)))
        left = (w - W) // 2 + dx
        top = (h - H) // 2 + dy
        frame.crop((left, top, left + W, top + H)).save(
            frames_dir / f"{i:04d}.jpg", "JPEG", quality=92
        )

    video = OUT / "pothole-demo.mp4"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-framerate", str(fps), "-i", str(frames_dir / "%04d.jpg"),
            "-t", str(seconds), "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "24", "-pix_fmt", "yuv420p", str(video),
        ],
        check=True,
    )
    for f in frames_dir.glob("*.jpg"):
        f.unlink()
    frames_dir.rmdir()
    print(f"wrote {video}")


if __name__ == "__main__":
    main()
