# Road Report — evidence annex prototype

Turns a phone video of a pothole into a 2-page evidence annex a citizen can attach to an official complaint. Rawalpindi pilot. **Not a government document.**

**Live app: <https://pothole-report-rawalpindi.fly.dev>** · [Example report](https://pothole-report-rawalpindi.fly.dev/r/RWP-2026-000001)

[![Road Report capture screen](docs/app-home.png)](https://pothole-report-rawalpindi.fly.dev)

Open the live link, choose a video, click the map to drop a pin, tick the capture
confirmation, and press **Build my annex**. The report page shows the frames,
severity, suggested authority, and a cost range, with a download link for the PDF.

## What's here

```
SPEC.md                  prototype spec: scope, data model, cost model, risks
HANDOFF.md               locked decisions, current state, deploy notes
sample-report.json       the data shape the annex is rendered from
Dockerfile               image with ffmpeg, WeasyPrint deps and fonts
fly.toml                 one Fly Machine, 3 GB volume at /data
docs/app-home.png        screenshot used in this README
app/
  main.py                FastAPI routes and the upload → pipeline flow
  storage.py             JSON-file storage, RWP-YYYY-NNNNNN ids
  config.py              paths and limits
  data/
    segments.json        20 approximate Rawalpindi geofences + authorities
    rate_card.json       illustrative Punjab C&W MRS rates (placeholder)
  pipeline/
    frames.py            ffmpeg probe, 1 fps extraction, 4 sharpest frames
    analysis.py          Pillow-only heuristic: coin scale + dark pothole blob
    authority.py         point-in-polygon lookup, nearest-segment fallback
    cost.py              line items + planning range, never a single quote
    mapgen.py            OSM tile map, schematic SVG fallback
    geo.py               best-effort reverse geocoding
    annex.py             Jinja2 → WeasyPrint 2-page A4 PDF
  templates/             index form, report view, annex template
  static/                CSS, map/upload JS, vendored Leaflet 1.9.4
scripts/
  make_demo_video.py     synthetic road + coin + pothole clip
data/                    reports, frames, maps, cached tiles (created at runtime)
run.sh                   start uvicorn on 127.0.0.1:8000
annex/                   original static template + rendered demo PDF
validation/              officer validation pack and citizen sheet
```

## Routes

| Route | Purpose |
| --- | --- |
| `GET /` | capture form, Leaflet pin, recent reports |
| `POST /api/reports` | upload video + pin, run pipeline, return JSON |
| `GET /api/reports/{id}` | report JSON |
| `GET /r/{id}` | report page with corrections form |
| `POST /r/{id}/correct` | save a severity/area/coin correction |
| `GET /r/{id}/annex.pdf` | render and download the 2-page annex |
| `GET /r/{id}/annex.html` | browser preview of the annex |
| `GET /media/{id}/...` | frames and map files |
| `GET /health` | liveness check |

## Build the static PDFs

```bash
.venv/bin/python annex/build.py       # → annex/out/annex-demo.pdf
.venv/bin/python validation/build.py  # → validation/out/validation-kit.pdf and citizen-sheet.pdf
```

## What is real vs placeholder

- **Placeholder:** the MRS unit rates, the 20 geofences, the demo clip, and the depth assumption (8 cm). Replace them before any real submission.
- **Real as design:** the 2-page structure, the disclaimer, the verify-authority label, the cost range with assumptions, the Urdu summary, the SHA-256 evidence block, user corrections, and the “cost withheld if no coin” rule.
- **Heuristic, not trained:** the CV baseline uses a luminance threshold and connected components. It is not a detector. Area can be wrong by tens of percent; confidence is always shown and can be corrected.

## Limits

- One defect per upload; frames only, the original video is deleted after analysis.
- Authority follows the pin through approximate pilot polygons; always verify the department.
- Cost is a planning range from illustrative rates, never a quotation or completion promise.
- Public deployment: no accounts and no rate limit; report IDs are sequential, so anyone with the link can read reports. Pages send `noindex` but are not access-controlled.
- JSON files on one volume and a single-process pipeline, so the app runs as one Machine.

## Validation

The officer pack is in `validation/README.md`. Gate: at least 2 of 3 readers accept or would act on the annex before investing in a trained model.

## Licence note

If a later CV baseline uses Ultralytics YOLO, it is AGPL-3.0. Fine for a prototype; before commercial use, switch to an Apache-2.0 model (Mask R-CNN / Detectron2) or buy a licence.
