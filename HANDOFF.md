# Session handoff — Road Report prototype

**One line:** A web app that turns a phone video of a pothole into a 2-page evidence annex a citizen can attach to an official road complaint. Rawalpindi pilot. Not a government document.

**Date:** 10 Dec 2026 · **State:** full local app running (FastAPI + Jinja2 + Pillow + WeasyPrint); heuristic CV, not trained.

---

## Locked decisions

| Area | Decision |
|---|---|
| Country / first city | Pakistan / Rawalpindi. Multi-city later, one city until it works. |
| Product role | Supplementary evidence annex attached to a Citizen's Portal complaint or handed to a ward officer. Not an official filing. |
| Authority mapping | Geofences + road class (NHA / Cantonment / DHA-Bahria / municipal). No scraping. Print "verify before filing". Start with 20 manually verified road segments. |
| Cost anchor | Punjab C&W Market Rate System (MRS), patch-repair item, per m². |
| Cost presentation | Range + assumptions + confidence. Never an exact quote. |
| Scale reference | Rs 10 coin, flat beside the defect; guided top-down capture; reject oblique shots. |
| Location | Upload + **mandatory map pin** (gallery uploads have no GPS). |
| Media | Frames only (4–6), no full-video retention; on-device blur of faces/plates. |
| Report | 2-page A4 annex: English + Urdu summary block on page 1. |
| Cold start | Baseline model + user corrections as labels; human spot-check on first 50. |
| Cut from v1 | Full Urdu translation, native/mobile app, multiple defects per video, accounts, outcome tracking, exact PKR quote, exact completion date. |

**Unresolved:** no budget ceiling ("free tools / prototype") and **no officer validation planned** — the top risk.

## What exists

```
road-report/
  SPEC.md                 full prototype spec (scope, data model, API, cost formulas, capture protocol, risks)
  sample-report.json      data shape the annex renders from
  README.md               run instructions, routes, limits
  Dockerfile              Fly.io image: ffmpeg + WeasyPrint deps + fonts
  fly.toml                one Machine, 3 GB volume at /data, Singapore region
  .dockerignore           keeps local media and runtime data out of the image
  app/                    working local app (see below)
  data/                   runtime reports, frames, maps, tile cache
  run.sh                  start uvicorn on 127.0.0.1:8000
  scripts/make_demo_video.py  synthetic pothole clip for testing
  annex/
    annex.html            2-page A4 template
    map.svg               placeholder location map
    build.py              WeasyPrint renderer
    out/annex-demo.pdf    rendered demo, 2 pages A4, fonts embedded
  validation/
    validation-kit.html   officer interview pack (briefing, 5 questions, scoring, gate)
    citizen-sheet.html    1-page sheet for a citizen reader (framing + adapted questions)
    build.py              WeasyPrint renderer (both PDFs)
    out/validation-kit.pdf  rendered pack, 4 pages A4
    out/citizen-sheet.pdf   rendered citizen sheet, 1 page A4
    README.md             how to run the interviews
  .venv/                  local Python venv (Do NOT move — recreate it)
```

## App (implemented)

- `app/main.py`: capture form, upload, synchronous pipeline, report page, corrections, PDF/HTML annex.
- `app/pipeline/frames.py`: ffprobe + ffmpeg at 1 fps, Laplacian-variance sharpness via Pillow, keep 4 frames at max 1280 px.
- `app/pipeline/analysis.py`: Pillow-only heuristic. Bright round component = coin (scale); largest dark component = pothole (area). Median across frames. No OpenCV/numpy dependency.
- `app/pipeline/authority.py`: point-in-polygon over 20 approximate Rawalpindi segments, nearest-segment fallback; always “verify before filing”.
- `app/pipeline/cost.py`: MRS line items + 15% overhead + 20% contingency, −15%/+40% range, rounded to PKR 100; `None` if no calibrated area.
- `app/pipeline/mapgen.py`: OSM tiles with cache, schematic SVG fallback.
- `app/pipeline/annex.py`: Jinja2 template + WeasyPrint, 2-page A4, frames/map loaded from the report directory.
- Storage: JSON files under `data/reports/RWP-YYYY-NNNNNN/`, report ids increment in `data/counter.json`; uploaded video deleted after analysis.

**Verified in this session:** demo clip → 0.36 m², HIGH severity, coin detected in 4/4 frames, Saidpur Road geofence → Rawalpindi Municipal Corporation, cost PKR 2,500–4,100 (placeholder rates).

## Deployment (Fly.io)

- Live at <https://pothole-report-rawalpindi.fly.dev>; app `pothole-report-rawalpindi` (Fly hostnames are lowercase); primary region `sin`.
- One `shared-cpu-1x` 1 GB Machine with a 3 GB volume `roadreport_data` mounted at `/data`.
- `ROADREPORT_DATA_DIR=/data` in `fly.toml`; local runs still use `./data`.
- Deploy with `fly deploy --ha=false`. Do not scale to two Machines: JSON storage and `counter.json` are single-writer and volumes are per-Machine.
- Public URL, no auth or rate limiting; report IDs are sequential, so anyone with the URL can read reports. Add an access gate before using it for sensitive locations.
- Responses send `X-Robots-Tag: noindex, nofollow` and `/robots.txt` disallows crawlers, so reports are unlisted but not access-controlled.
- First request after idle has a cold start; set `min_machines_running = 1` to keep it warm.
- Demo report `RWP-2026-000001` exists on the live volume (Saidpur Road, 0.301 m², HIGH, PKR 2,300–3,700).

## Still placeholder

- Punjab C&W MRS unit rates (`app/data/rate_card.json`, status `placeholder`).
- 20 geofence polygons (`app/data/segments.json`, approximate, dated 2026-12-10).
- Depth fixed at 8 cm, assumed not measured.
- CV is a threshold/blob heuristic, not a trained detector; confidence is labelled and user-correctable.

## Annex contents (implemented)

**Page 1:** "not a government document" banner; Urdu summary (location, severity, cost range, suggested authority, duration); location table (address, coords, road class, geofence, suggested authority + verify badge + confidence, cantonment caveat); map with pin; defect stats (severity HIGH, 0.42 m² coin-calibrated, ~8 cm assumed, low confidence); 4 frame slots; capture conditions (coin detected, angle, sharpness, full video kept = no).

**Page 2:** line-item cost table (dismantling, patch repair, tack coat, traffic management, subtotal, 15% overhead, 20% contingency); estimated total PKR 3,273; range **PKR 2,800–4,600** with the low/high logic explained; repair duration "1–3 working days"; six assumptions/limitations; MRS rate-reference box with URL/verification fields; evidence-integrity hashes; reporter/reviewer signature lines; full disclaimer.

## Cost model (as implemented)

```
patch_area = max(area_m2, severity_min_area) × 1.15
base       = patch_area × MRS_patch_rate_per_m2
subtotal   = base + tack coat + traffic management
total      = subtotal + 15% overhead + 20% contingency
range      = ~ −15% / +40% (depth + sub-base uncertainty), rounded to PKR 100
```

If coin detection fails → no m², no cost; severity class only.

## Success criteria (prototype)

- 3 government readers say they would accept/act on the annex.
- 5 citizens complete a report unaided in under 10 minutes.
- 1 report filed and acknowledged.
- Coin detected + angle accepted in ≥ 70% of guided captures.
- Cost range contains actual cost in ≥ 60% of a 20-hole tape-measured spot check.

## Known placeholders in the demo PDF

- 4 video frames (drawn placeholders)
- map geometry (stylised SVG)
- MRS unit rates (illustrative)
- SHA-256 values (sample)

## Next steps, in order

1. Run the officer validation pack (`validation/out/validation-kit.pdf` + `annex/out/annex-demo.pdf`): 3 readers, 5 questions, one scoring sheet each. Gate: at least 2 of 3 accept or would act.
2. Verify the MRS rate card against the current Punjab C&W document and replace `app/data/rate_card.json`.
3. Replace the 20 approximate geofences with surveyed boundaries and confirmed authority names.
4. Field-test the coin heuristic on 20 tape-measured holes; record area error before trusting the cost range.
5. Only then invest in a trained detector (Apache-2.0 model) and wire corrections back into training data.

## Licence warning

Ultralytics YOLO is **AGPL-3.0** — fine for a prototype, needs a commercial licence or an Apache-2.0 model (Mask R-CNN / Detectron2) before productizing.

## Moving the folder

```bash
mv /home/y2ksurviver/road-report /path/to/new-folder/
cd /path/to/new-folder/road-report
rm -rf .venv
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python annex/build.py
```

Venvs contain absolute paths, so recreate rather than move `.venv`.
