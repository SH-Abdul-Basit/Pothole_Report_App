"""Render the 2-page annex from a report dict with Jinja2 + WeasyPrint."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from ..config import RATE_CARD_PATH, TEMPLATE_VERSION, TEMPLATES_DIR
from ..storage import report_dir
from .cost import card

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)

SEVERITY_URDU = {"low": "ہلکا", "medium": "درمیانہ", "high": "شدید", "unknown": "غیر واضح"}
CONFIDENCE_LABEL = {"low": "Low", "medium": "Medium", "high": "High", "user_corrected": "Corrected"}


def _fmt_int(value: int | float) -> str:
    return f"{int(round(value)):,}"


def _parse_dt(report: dict) -> datetime:
    try:
        return datetime.fromisoformat(report["created_at"])
    except Exception:
        return datetime.now()


def _severity_label(severity: str) -> str:
    return {"low": "LOW", "medium": "MEDIUM", "high": "HIGH"}.get(severity, "UNKNOWN")


def _cost_context(cost: dict | None) -> dict | None:
    if not cost:
        return None
    c = dict(cost)
    c["items"] = [
        {
            **it,
            "qty_text": f"{it['qty']:g} {it['unit']}",
            "rate_text": _fmt_int(it["rate_pkr"]),
            "amount_text": _fmt_int(it["amount_pkr"]),
        }
        for it in cost["items"]
    ]
    c["subtotal_text"] = _fmt_int(cost["subtotal_pkr"])
    c["overhead_text"] = _fmt_int(cost["overhead_pkr"])
    c["contingency_text"] = _fmt_int(cost["contingency_pkr"])
    c["total_text"] = _fmt_int(cost["total_pkr"])
    c["low_text"] = _fmt_int(cost["total_low_pkr"])
    c["high_text"] = _fmt_int(cost["total_high_pkr"])
    return c


def build_context(report: dict) -> dict:
    dt = _parse_dt(report)
    loc = report.get("location", {})
    defect = report.get("defect", {})
    capture = report.get("capture", {})
    media = report.get("media", [])
    cost = report.get("cost")
    card_data = card()

    has_cost = bool(cost and defect.get("area_m2") is not None)
    cost_ctx = _cost_context(cost) if has_cost else None

    area = defect.get("area_m2")
    severity = defect.get("severity", "medium")
    confidence = defect.get("confidence", "low")

    frame_slots = []
    for i in range(4):
        if i < len(media):
            m = media[i]
            frame_slots.append(
                {
                    "n": i + 1,
                    "src": m.get("storage_path", f"frames/{i + 1:02d}.jpg"),
                    "caption": f"Frame {i + 1}" + (f" · {m.get('t_s', 0):g} s" if m.get("t_s") is not None else ""),
                }
            )
        else:
            frame_slots.append({"n": i + 1, "src": None, "caption": "No frame extracted"})

    angle_ok = defect.get("angle_ok")
    if angle_ok is True:
        angle_html = '<span class="ok">Pass</span> — coin circular'
    elif angle_ok is False:
        angle_html = '<span class="bad">Fail</span> — coin foreshortened'
    else:
        angle_html = '<span class="unknown">Not measured</span>'

    if defect.get("coin_detected"):
        coin_html = '<span class="ok">Yes</span> — Rs 10'
    else:
        coin_html = '<span class="bad">No</span>'

    sharpness_html = '<span class="ok">Pass</span>' if media else '<span class="bad">Fail</span>'

    if area is not None:
        area_display = f"{area:.2f} m²"
        area_note = "coin-calibrated"
        diam = defect.get("equivalent_diameter_cm")
        description = (
            "Single depression detected in the wearing course"
            + (f", about {diam:.0f} cm across" if diam else "")
            + ". Boundaries are approximate and derived from the coin reference; one defect only, adjacent failures not assessed."
        )
    elif defect.get("detected") is False:
        area_display = "—"
        area_note = "not detected"
        description = (
            "No pothole-like dark area was detected in the kept frames. This report should be "
            "refilmed closer to the defect before it is attached to a complaint."
        )
    else:
        area_display = "—"
        area_note = "not measured"
        description = (
            "Single depression detected in the wearing course. No scale reference was found, so its size is not reported. "
            "One defect only; adjacent failures not assessed."
        )

    duration_s = capture.get("duration_s") or 0
    duration_text = f"{duration_s:.0f} s" if duration_s else "not recorded"

    map_file = loc.get("map_file", "map.svg")
    map_caption = (
        "Pin location for orientation only. © OpenStreetMap contributors. Not a survey."
        if map_file.endswith(".jpg")
        else "Schematic pin location for orientation only. Not a survey, no street data."
    )

    if cost_ctx:
        urdu_cost = f"{cost_ctx['low_text']} سے {cost_ctx['high_text']} روپے"
    else:
        urdu_cost = "دستیاب نہیں (پیمانے کی تصویر نہیں ملی)"

    return {
        "id": report.get("id", ""),
        "generated_date": dt.strftime("%d %b %Y"),
        "generated_time": dt.strftime("%H:%M"),
        "template_version": TEMPLATE_VERSION,
        "address": loc.get("address_text", "Pinned location"),
        "lat_s": f"{float(loc.get('lat', 0)):.5f}",
        "lng_s": f"{float(loc.get('lng', 0)):.5f}",
        "road_class_label": loc.get("road_class_label", "Road class unknown"),
        "geofence_name": loc.get("geofence_name", "No verified pilot segment"),
        "geofence_source": "(pilot geofence, approximate)" if loc.get("geofence_id") else "",
        "authority": loc.get("authority_name", "Unverified — confirm locally"),
        "authority_confidence_label": CONFIDENCE_LABEL.get(loc.get("authority_confidence", "low"), "Low"),
        "verify_note": loc.get("verify_note", "Verify before filing."),
        "map_file": map_file,
        "map_caption": map_caption,
        "severity": severity,
        "severity_label": _severity_label(severity),
        "area_display": area_display,
        "area_note": area_note,
        "depth_display": "~8 cm",
        "depth_note": "assumed",
        "confidence_label": CONFIDENCE_LABEL.get(confidence, "Low"),
        "confidence_note": defect.get("confidence_note", "uncalibrated"),
        "description": description,
        "frame_slots": frame_slots,
        "frame_count": len(media),
        "map_file_name": map_file,
        "capture": {
            "date_time": f"{dt.strftime('%d %b %Y')}, {dt.strftime('%H:%M')} PKT",
            "weather": capture.get("weather", "not recorded"),
            "device": capture.get("device", "phone"),
            "duration": duration_text,
            "coin_html": coin_html,
            "angle_html": angle_html,
            "sharpness_html": sharpness_html,
        },
        "has_cost": has_cost,
        "cost": cost_ctx,
        "duration_text": report.get("time_estimate", {}).get("text", "1–3 working days of patching work"),
        "rate_card_name": f"{card_data.get('province', 'Punjab')} {card_data.get('system', 'C&W MRS')} {card_data.get('fiscal_year', '')}".strip(),
        "rate_status": card_data.get("status", "placeholder"),
        "rate_source_url": card_data.get("source_url") or "[insert current MRS document URL]",
        "rate_verified_on": card_data.get("verified_on") or "[dd/mm/yyyy]",
        "rate_verified_by": card_data.get("verified_by") or "[name]",
        "integrity": {
            "video_sha256": report.get("integrity", {}).get("video_sha256", ""),
            "frame_count": len(media),
            "generated_at": f"{dt.strftime('%d %b %Y')} {dt.strftime('%H:%M')}",
        },
        "urdu": {
            "location": loc.get("address_text", "پن شدہ مقام"),
            "severity": SEVERITY_URDU.get(severity, "درمیانہ"),
            "cost": urdu_cost,
            "authority": loc.get("authority_name", "غیر تصدیق شدہ"),
            "duration": "1 سے 3 کام کے دن",
        },
    }


def render_html(report: dict) -> str:
    return _env.get_template("annex.html.j2").render(**build_context(report))


def render_pdf(report: dict, out_path: Path | None = None) -> Path:
    d = report_dir(report["id"])
    d.mkdir(parents=True, exist_ok=True)
    target = Path(out_path) if out_path else d / "annex.pdf"
    html = render_html(report)
    HTML(string=html, base_url=str(d) + "/").write_pdf(str(target))
    return target


def render_to_string(report: dict) -> str:
    return render_html(report)
