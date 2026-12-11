# Road Defect Evidence Annex — Prototype Spec

**One line:** A web tool that turns a phone video of a pothole into a 2-page evidence annex a citizen can attach to an official complaint.

**Status:** Prototype spec. Rawalpindi only. Evidence document, not an official government document.

---

## 1. Non-goals (v1)

- Not an official filing channel. No claim of government endorsement.
- No login, accounts, profiles, or social features.
- No auto-submission to any portal. The user files; we supply evidence.
- No exact repair quote. Ranges only, with stated assumptions.
- No multiple defects per video. One submission = one defect.
- No native app. Web/PWA only.
- No full Urdu translation. Urdu summary block on page 1 only.
- No outcome tracking dashboard. A single "was it fixed?" status field is allowed later.

## 2. Primary user journey

1. User records a 10–20 s video: camera top-down, Rs 10 coin flat beside the pothole, slow pass over the hole.
2. Uploads it on the web app, drops a **map pin** (mandatory — gallery uploads lose GPS).
3. App extracts frames, detects the pothole + coin, estimates area from coin scale, classifies severity.
4. App looks up the geofence + road class to suggest the likely authority, marked "verify".
5. App builds a 2-page PDF: evidence on page 1, cost basis + limitations on page 2.
6. User downloads/shares the PDF, files a complaint (Citizen's Portal or in person), attaches the annex.

## 3. Scope decisions (locked)

| Decision | Choice |
|---|---|
| Country / first city | Pakistan / Rawalpindi |
| Authority mapping | Geofences + road class; no scraping |
| Cost anchor | Punjab C&W Market Rate System (MRS), patch repair item |
| Cost presentation | Range + assumptions + confidence, never a single quote |
| Scale reference | Rs 10 coin, guided top-down capture |
| Location | Mandatory map pin |
| Media | Frames only; no full-video retention |
| Report | 2-page annex, English + Urdu summary block |
| First phase | Baseline model + user corrections; human spot-check on first 50 |
| Validation | Officer review before public launch |

## 4. Architecture

```
Browser (Next.js PWA)
  ├─ capture/upload + pin (Leaflet/OSM)
  └─ report view + PDF download
        │
        ▼
API (Next.js route handlers or FastAPI)
  ├─ POST /reports            create draft {pin, consent, capture_ack}
  ├─ POST /reports/:id/media  upload video → ffmpeg frame extraction → store frames
  ├─ POST /reports/:id/analyze run CV on frames → defect + severity + area
  ├─ POST /reports/:id/correct user corrections (labels)
  ├─ GET  /reports/:id        report JSON (sample-report.json shape)
  └─ GET  /reports/:id/annex.pdf render HTML → PDF
        │
        ▼
Postgres (Supabase) + object storage (frames, PDFs)
Geofence + rate-card tables (curated JSON, versioned)
```

**Frame extraction:** 1 fps, keep 4–6 sharpest frames, drop blurry ones (Laplacian variance threshold). Store JPEGs, max 1280 px wide.

**CV baseline:** YOLOv8-seg or Mask R-CNN, fine-tuned on local labels. Prototype inference runs offline on the developer machine; runtime inference only for demo. ⚠️ Ultralytics YOLO is AGPL-3.0 — fine for a prototype, needs a commercial licence or an Apache-2.0 model (Mask R-CNN / Detectron2) before productizing.

**Coin scale:** detect coin, require it roughly circular (ellipticity > 0.8) and coplanar with the road. If not, reject the capture and ask for a retry. Area = pothole pixel area × (coin real diameter / coin pixel diameter)².

## 5. Data model

```
reports(id, created_at, status, device_id, consent_training, capture_ack)
locations(report_id, lat, lng, address_text, road_class, geofence_id, authority_name, authority_confidence)
defects(report_id, type, severity, area_m2, depth_cm, reference, angle_ok, coin_detected)
media(report_id, kind, storage_path, sha256, captured_at)
corrections(report_id, field, model_value, user_value, created_at)   -- labels
rate_cards(id, province, fiscal_year, item, unit, rate_pkr, source_url, fetched_at)
geofences(id, name, authority, geometry, source, verified_on, notes)
annex_documents(report_id, pdf_path, generated_at, template_version)
```

## 6. Cost model

```
area_m2        = coin-calibrated pothole area
severity       = small | medium | large, mapped to a typical repair area band
patch_area     = max(area_m2, severity_min_area) × 1.15 (square-up margin)
base           = patch_area × MRS_patch_rate_per_m2
extras         = tack coat + edge sealing + traffic management (lump sum)
subtotal       = base + extras
overhead       = subtotal × overhead_pct          (default 15%)
contingency    = subtotal × contingency_pct       (default 20%, sub-base unknown)
total_low      = subtotal × 1.05 + overhead
total_high     = subtotal × (1 + contingency) + overhead
```

- Round to the nearest PKR 100.
- Show low/high, the MRS item and fiscal year, and every assumption on page 2.
- If coin detection fails → no m², no cost. Severity class only. Do not guess.

**Time:** coarse only ("1–3 working days of patching work"), subject to crew availability and weather. No calendar date promise.

## 7. Authority model

- Source polygons: OSM (cantonment, municipal, DHA/Bahria boundaries) + manual correction.
- Road class: NHA (N-5 / Islamabad–Srinagar Highway) → NHA; inside cantonment → Cantonment Board; inside DHA/Bahria → the society; else municipal.
- Start with **20 manually verified road segments** in one Rawalpindi area. Ship a lookup table, not a general model.
- Always print: "Suggested authority — verify before filing." Confidence shown as high/medium/low.
- Owner of the data: one named person, monthly review, `verified_on` date on every geofence row.

## 8. Capture protocol (shown in-app)

1. Stand at the edge of the road, not in traffic.
2. Place a **Rs 10 coin flat** beside the pothole.
3. Hold the phone **directly above** the hole, screen parallel to the road.
4. Record 10–20 s, moving slowly across the hole.
5. Do not zoom. Do not shoot into the sun.
6. App checks: coin detected, angle within tolerance, sharpness, brightness. Reject and re-prompt if any fail.

The consent checkbox is **not** a substitute for these checks. Capture quality is enforced by the app, not by the user's promise.

## 9. Privacy and retention

- Upload **frames only**, never the full video by default.
- On-device blur of faces and number plates before upload; if blur fails, upload is blocked with a retry prompt.
- Frames retained 30 days for report regeneration; training use only with explicit consent (`consent_training`).
- No public gallery. Reports accessible by unguessable link only.
- Device ID, not identity. Reporter name/contact optional and printed only if provided.
- Deletion request endpoint: purge frames + PDF.

## 10. Build order

1. **Annex template + fake data** → print it (this repo).
2. **Officer test** → 3 readers, 5 questions, notes. Stop if the document is rejected.
3. Capture + pin + frame extraction.
4. Coin detection + area estimate + severity baseline.
5. Geofence lookup for 20 segments.
6. MRS rate card + cost range.
7. PDF rendering from real report JSON.
8. User corrections → labeled dataset → retrain.

## 11. Success criteria (prototype)

- 3 government readers say they would accept/act on the annex.
- 5 citizens complete a report unaided in under 10 minutes.
- 1 report filed and acknowledged.
- Coin detected and angle accepted in ≥ 70% of guided captures.
- Cost range contains the eventual actual cost in ≥ 60% of a 20-hole spot check (manual tape measurement).

## 12. Risks

| Risk | Mitigation |
|---|---|
| No officer validation | Block public launch on 3 officer interviews |
| Coin not detected / oblique shots | Guided capture + hard rejection, not a checkbox |
| Uncalibrated CV overstates area | Coin scale mandatory; otherwise severity only |
| Wrong authority | "Verify" label + confidence + 20 verified segments only |
| MRS rates stale | Versioned rate card with fiscal year + source URL |
| Privacy complaint | Frames only, on-device blur, 30-day retention, deletion endpoint |
| "Official report" claim | Fixed disclaimer on page 1 and footer of page 2 |
| Free-tier limits | Frames only, 1280 px, 30-day expiry, CPU inference offline |

## 13. Open questions

- Which Rawalpindi area for the first 20 segments? (Saidpur Road / Satellite Town / Saddar?)
- Which MRS item exactly — "patch repair" composite, or dismantle + asphalt + tack as separate lines?
- Who is the named geofence maintainer?
- Is a Rs 10 coin reliable at 1–2 m in low light, or is an A4 sheet better in practice?
- Minimum viable Urdu: summary block only, or also the cost table headings?

---

*Template version 0.1 — 10 Dec 2026. Rates in the demo annex are placeholders; replace with the current Punjab C&W MRS item rates before any real use.*
