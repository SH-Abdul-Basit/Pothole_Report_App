"""Video probing and frame extraction with ffmpeg + Pillow.

Deliberately avoids OpenCV/numpy: this prototype only needs downscaling,
a sharpness proxy and JPEG output. Fewer dependencies, same behaviour.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat

from ..config import FRAME_KEEP, FRAME_MAX_WIDTH, VIDEO_MAX_SECONDS

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")

LAPLACIAN = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1)


class FrameError(RuntimeError):
    pass


def _run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe_video(path: Path) -> dict:
    if not FFPROBE:
        raise FrameError("ffprobe is not installed")
    try:
        proc = _run(
            [
                FFPROBE, "-v", "error", "-print_format", "json",
                "-show_format", "-show_streams", str(path),
            ],
            timeout=30,
        )
    except subprocess.TimeoutExpired as exc:
        raise FrameError("ffprobe timed out") from exc
    if proc.returncode != 0:
        raise FrameError(f"could not read video: {proc.stderr.strip()[:300]}")

    data = json.loads(proc.stdout or "{}")
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    if not video:
        raise FrameError("no video stream found")

    duration = float(fmt.get("duration") or video.get("duration") or 0)
    return {
        "duration_s": round(duration, 2),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "codec": video.get("codec_name", ""),
        "size_bytes": int(fmt.get("size") or 0),
    }


def _read_resized(path: Path, max_width: int) -> Image.Image | None:
    try:
        img = Image.open(path)
        img.load()
    except Exception:
        return None
    img = img.convert("RGB")
    if img.width > max_width:
        scale = max_width / float(img.width)
        img = img.resize((max_width, max(1, int(round(img.height * scale)))), Image.LANCZOS)
    return img


def _sharpness(img: Image.Image) -> float:
    """Variance of a Laplacian response — a focus proxy, not a metric."""
    gray = img.convert("L")
    if gray.width > 720:
        scale = 720 / float(gray.width)
        gray = gray.resize((720, max(1, int(round(gray.height * scale)))), Image.BILINEAR)
    edges = gray.filter(LAPLACIAN)
    return float(ImageStat.Stat(edges).var[0])


def _candidates(files: list[Path], max_width: int, fps: float) -> list[dict]:
    out: list[dict] = []
    for f in files:
        img = _read_resized(f, max_width)
        if img is None:
            continue
        try:
            idx = int(f.stem.split("_")[-1])
        except ValueError:
            idx = len(out)
        out.append(
            {
                "index": idx,
                "t_s": round(idx / fps, 2),
                "img": img,
                "sharpness": _sharpness(img),
                "brightness": float(ImageStat.Stat(img.convert("L")).mean[0]),
                "width": int(img.width),
                "height": int(img.height),
            }
        )
    return out


def extract_frames(
    video: Path,
    out_dir: Path,
    keep: int = FRAME_KEEP,
    max_width: int = FRAME_MAX_WIDTH,
    max_seconds: int = VIDEO_MAX_SECONDS,
) -> list[dict]:
    """Extract 1 fps frames, keep the sharpest `keep`, write 01.jpg … NN.jpg."""
    if not FFMPEG:
        raise FrameError("ffmpeg is not installed")

    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "_raw"
    raw.mkdir(exist_ok=True)

    try:
        attempts = [(1.0, max_seconds), (4.0, max_seconds)]
        files: list[Path] = []
        fps_used = 1.0
        for fps, limit in attempts:
            for old in raw.glob("*.jpg"):
                old.unlink(missing_ok=True)
            proc = _run(
                [
                    FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(video), "-t", str(limit),
                    "-vf", f"fps={fps}", "-q:v", "2",
                    str(raw / "f_%04d.jpg"),
                ],
                timeout=150,
            )
            files = sorted(raw.glob("f_*.jpg"))
            fps_used = fps
            if len(files) >= 2:
                break
            if proc.returncode != 0 and not files:
                raise FrameError(f"ffmpeg failed: {proc.stderr.strip()[:300]}")

        if not files:
            raise FrameError("no frames could be extracted from this video")

        candidates = _candidates(files, max_width, fps_used)
    finally:
        shutil.rmtree(raw, ignore_errors=True)

    if not candidates:
        raise FrameError("extracted frames could not be read")

    usable = [
        c for c in candidates
        if 18 <= c["brightness"] <= 242 and c["sharpness"] >= 8
    ]
    pool = usable if len(usable) >= min(keep, len(candidates)) else candidates

    chosen = sorted(pool, key=lambda c: c["sharpness"], reverse=True)[:keep]
    chosen.sort(key=lambda c: c["index"])

    frames: list[dict] = []
    for i, c in enumerate(chosen, start=1):
        name = f"{i:02d}.jpg"
        target = out_dir / name
        c["img"].save(target, "JPEG", quality=88, optimize=True)
        frames.append(
            {
                "filename": name,
                "t_s": c["t_s"],
                "sharpness": round(c["sharpness"], 1),
                "brightness": round(c["brightness"], 1),
                "width": c["width"],
                "height": c["height"],
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            }
        )

    return frames
