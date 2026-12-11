"""Road Report — local prototype server.

Run:  .venv/bin/uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import hashlib
import shutil
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import storage
from .config import (
    APP_NAME,
    APP_VERSION,
    MAX_UPLOAD_MB,
    REPORTS_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    TMP_DIR,
)
from .pipeline import analysis, annex, authority, cost, geo, mapgen
from .pipeline.frames import FrameError, extract_frames, probe_video

app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/media", StaticFiles(directory=str(REPORTS_DIR)), name="media")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@app.middleware("http")
async def keep_reports_out_of_search(request: Request, call_next):
    """The pilot is public but unlisted; reports carry home-adjacent locations."""
    response = await call_next(request)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /\n")

ALLOWED_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv", ".3gp"}
SEVERITIES = {"low", "medium", "high"}


def _device_label(user_agent: str) -> str:
    ua = user_agent or ""
    if "iPhone" in ua:
        return "iPhone"
    if "iPad" in ua:
        return "iPad"
    if "Android" in ua:
        return "Android phone"
    return "Desktop browser"


def _report_summary(report: dict) -> dict:
    loc = report.get("location", {})
    defect = report.get("defect", {})
    c = report.get("cost") or {}
    try:
        dt = datetime.fromisoformat(report.get("created_at", ""))
        when = dt.strftime("%d %b %Y, %H:%M")
    except Exception:
        when = report.get("created_at", "")
    return {
        "id": report.get("id", ""),
        "when": when,
        "address": loc.get("address_text", "Pinned location"),
        "severity": defect.get("severity", "medium"),
        "severity_label": {
            "low": "LOW",
            "medium": "MEDIUM",
            "high": "HIGH",
            "unknown": "UNKNOWN",
        }.get(
            defect.get("severity", "medium"), "—"
        ),
        "authority": loc.get("authority_name", ""),
        "cost_range": (
            f"PKR {c.get('total_low_pkr', 0):,} – {c.get('total_high_pkr', 0):,}" if c else "Not estimated"
        ),
        "area": defect.get("area_m2"),
        "url": f"/r/{report.get('id', '')}",
    }


def _report_view(report: dict) -> dict:
    loc = report.get("location", {})
    defect = report.get("defect", {})
    c = report.get("cost") or {}
    try:
        dt = datetime.fromisoformat(report.get("created_at", ""))
        when = dt.strftime("%d %b %Y · %H:%M PKT")
    except Exception:
        when = report.get("created_at", "")

    frames = [
        {
            "url": m.get("url", ""),
            "caption": f"Frame {i + 1}",
            "t_s": m.get("t_s"),
        }
        for i, m in enumerate(report.get("media", []))
    ]
    return {
        "report": report,
        "id": report.get("id", ""),
        "when": when,
        "address": loc.get("address_text", "Pinned location"),
        "lat": loc.get("lat"),
        "lng": loc.get("lng"),
        "road_class_label": loc.get("road_class_label", ""),
        "geofence_name": loc.get("geofence_name", ""),
        "authority": loc.get("authority_name", ""),
        "authority_confidence": loc.get("authority_confidence", "low"),
        "verify_note": loc.get("verify_note", ""),
        "severity": defect.get("severity", "medium"),
        "detected": defect.get("detected", True),
        "severity_label": {
            "low": "LOW",
            "medium": "MEDIUM",
            "high": "HIGH",
            "unknown": "UNKNOWN",
        }.get(
            defect.get("severity", "medium"), "—"
        ),
        "area_m2": defect.get("area_m2"),
        "coin_detected": defect.get("coin_detected", False),
        "angle_ok": defect.get("angle_ok"),
        "confidence": defect.get("confidence", "low"),
        "confidence_label": {
            "low": "Low",
            "medium": "Medium",
            "high": "High",
            "user_corrected": "Corrected",
        }.get(defect.get("confidence", "low"), "Low"),
        "confidence_note": defect.get("confidence_note", ""),
        "notes": defect.get("notes", []),
        "cost": c if c else None,
        "has_cost": bool(c),
        "duration_text": report.get("time_estimate", {}).get("text", "1–3 working days"),
        "frames": frames,
        "frame_count": len(frames),
        "map_url": f"/media/{report.get('id')}/{loc.get('map_file', 'map.svg')}",
        "pdf_url": f"/r/{report.get('id')}/annex.pdf",
        "html_url": f"/r/{report.get('id')}/annex.html",
        "api_url": f"/api/reports/{report.get('id')}",
        "corrections": report.get("corrections", []),
    }


@app.get("/health")
def health():
    return {"ok": True, "app": APP_NAME, "version": APP_VERSION}


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    reports = [_report_summary(r) for r in storage.list_reports(8)]
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "reports": reports,
            "app_version": APP_VERSION,
            "max_mb": MAX_UPLOAD_MB,
        },
    )


@app.post("/api/reports")
def create_report(
    request: Request,
    video: UploadFile = File(...),
    lat: float = Form(...),
    lng: float = Form(...),
    address: str = Form(""),
    device_id: str = Form(""),
    device: str = Form(""),
    capture_ack: bool = Form(False),
    consent_training: bool = Form(False),
):
    if not capture_ack:
        raise HTTPException(status_code=400, detail="Confirm the capture checklist before submitting.")
    if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        raise HTTPException(status_code=400, detail="Invalid pin coordinates.")

    suffix = Path(video.filename or "video.mp4").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="Unsupported video format. Use MP4, MOV, WebM or MKV.")

    report_id = storage.next_report_id()
    tmp_path = TMP_DIR / f"{report_id}{suffix}"
    digest = hashlib.sha256()
    total = 0
    limit = MAX_UPLOAD_MB * 1024 * 1024

    try:
        with tmp_path.open("wb") as out:
            while True:
                chunk = video.file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Video is larger than {MAX_UPLOAD_MB} MB. Trim it or lower the resolution.",
                    )
                digest.update(chunk)
                out.write(chunk)

        if total < 2000:
            raise HTTPException(status_code=400, detail="The uploaded file is too small to be a video.")

        meta = probe_video(tmp_path)
        if meta["duration_s"] <= 0.2:
            raise HTTPException(status_code=400, detail="The video is too short to analyse.")

        rdir = storage.report_dir(report_id)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "frames").mkdir(exist_ok=True)

        frames = extract_frames(tmp_path, rdir / "frames")
        frame_paths = [rdir / "frames" / f["filename"] for f in frames]
        result = analysis.analyze_frames(frame_paths)
        auth = authority.lookup(lat, lng)
        address_text = geo.location_text(lat, lng, address)
        map_file = mapgen.generate_map(lat, lng, rdir)
        cost_data = cost.compute_cost(result["area_m2"], result["severity"])

        created = storage.now()
        created_iso = storage.iso(created)
        capture_device = (device or "").strip()[:80] or _device_label(
            request.headers.get("user-agent", "")
        )

        media = []
        for i, f in enumerate(frames):
            media.append(
                {
                    "kind": "frame",
                    "storage_path": f"frames/{f['filename']}",
                    "url": storage.media_url(report_id, f"frames/{f['filename']}"),
                    "sha256": f["sha256"],
                    "t_s": f["t_s"],
                    "sharpness": f["sharpness"],
                    "captured_at": created_iso,
                }
            )

        report = {
            "id": report_id,
            "created_at": created_iso,
            "status": "annex_ready",
            "device_id": (device_id or "unknown")[:64],
            "consent_training": bool(consent_training),
            "capture_ack": True,
            "location": {
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "address_text": address_text,
                "road_class": auth["road_class"],
                "road_class_label": auth["road_class_label"],
                "geofence_id": auth["geofence_id"],
                "geofence_name": auth["geofence_name"],
                "authority_name": auth["authority_name"],
                "authority_confidence": auth["authority_confidence"],
                "verify_note": auth["verify_note"],
                "distance_m": auth["distance_m"],
                "map_file": map_file,
            },
            "defect": {
                "type": result["type"],
                "detected": result["detected"],
                "severity": result["severity"],
                "area_m2": result["area_m2"],
                "depth_cm": result["depth_cm"],
                "depth_basis": result["depth_basis"],
                "reference": result["reference"],
                "coin_detected": result["coin_detected"],
                "angle_ok": result["angle_ok"],
                "confidence": result["confidence"],
                "confidence_note": result["confidence_note"],
                "method": result["method"],
                "equivalent_diameter_cm": result["equivalent_diameter_cm"],
                "notes": result["notes"],
            },
            "media": media,
            "capture": {
                "device": capture_device,
                "weather": "not recorded",
                "time_local": created.strftime("%H:%M") + " PKT",
                "duration_s": meta["duration_s"],
                "coin_detected": result["coin_detected"],
                "angle_ok": result["angle_ok"],
                "sharpness_ok": bool(frames),
                "frames_kept": len(frames),
            },
            "cost": cost_data,
            "time_estimate": {
                "text": "1–3 working days of patching work",
                "caveat": "subject to crew availability, weather and traffic approval",
            },
            "integrity": {
                "video_sha256": digest.hexdigest(),
                "frame_count": len(frames),
                "edited": False,
                "generated_at": created.strftime("%d %b %Y %H:%M"),
            },
            "analysis": {
                "method": result["method"],
                "frames_analyzed": result["frames_analyzed"],
                "frames_with_coin": result["frames_with_coin"],
                "frames_with_area": result["frames_with_area"],
                "area_spread_pct": result["area_spread_pct"],
            },
            "corrections": [],
        }

        storage.save_report(report)
        return JSONResponse(
            {
                "id": report_id,
                "url": f"/r/{report_id}",
                "pdf": f"/r/{report_id}/annex.pdf",
                "report": report,
            },
            status_code=201,
        )

    except FrameError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        tmp_path.unlink(missing_ok=True)


@app.get("/api/reports/{report_id}")
def get_report(report_id: str):
    report = storage.load_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return JSONResponse(report)


@app.get("/r/{report_id}", response_class=HTMLResponse)
def report_page(request: Request, report_id: str):
    report = storage.load_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return templates.TemplateResponse(
        request, "report.html", {"v": _report_view(report)}
    )


@app.post("/r/{report_id}/correct")
def correct_report(
    report_id: str,
    severity: str = Form(...),
    area_m2: str = Form(""),
    coin_detected: str = Form("no"),
):
    report = storage.load_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    old = report.get("defect", {})
    new_severity = severity if severity in SEVERITIES else old.get("severity", "medium")
    coin = coin_detected in {"yes", "on", "true", "1"}

    new_area = old.get("area_m2") if coin else None
    if coin and area_m2.strip():
        try:
            new_area = round(float(area_m2), 3)
        except ValueError:
            raise HTTPException(status_code=400, detail="Area must be a number in square metres.")
        if not (0.001 <= new_area <= 25):
            raise HTTPException(status_code=400, detail="Area must be between 0.001 and 25 m².")

    report.setdefault("corrections", []).append(
        {
            "at": storage.iso(),
            "field": "severity/area/coin",
            "model": {
                "severity": old.get("severity"),
                "area_m2": old.get("area_m2"),
                "coin_detected": old.get("coin_detected"),
            },
            "user": {"severity": new_severity, "area_m2": new_area, "coin_detected": coin},
        }
    )
    report["defect"]["severity"] = new_severity
    report["defect"]["area_m2"] = new_area
    report["defect"]["coin_detected"] = coin
    report["defect"]["confidence"] = "user_corrected"
    report["defect"]["confidence_note"] = "corrected by reporter"
    report["cost"] = cost.compute_cost(new_area, new_severity) if new_area is not None else None
    storage.save_report(report)

    return RedirectResponse(url=f"/r/{report_id}", status_code=303)


@app.get("/r/{report_id}/annex.pdf")
def annex_pdf(report_id: str):
    report = storage.load_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    try:
        path = annex.render_pdf(report)
    except Exception as exc:  # pragma: no cover - surfaced to the user
        raise HTTPException(status_code=500, detail=f"Could not render PDF: {exc}") from exc
    return FileResponse(path, media_type="application/pdf", filename=f"{report_id}-annex.pdf")


@app.get("/r/{report_id}/annex.html", response_class=HTMLResponse)
def annex_html(report_id: str):
    report = storage.load_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    html = annex.render_html(report)
    # Browser preview: resolve frames/map against the media mount, while the PDF
    # keeps rendering them from the report directory on disk.
    html = html.replace("<head>", f'<head><base href="/media/{report_id}/">', 1)
    return HTMLResponse(html)
