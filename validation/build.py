#!/usr/bin/env python3
"""Render the officer validation pack and citizen sheet to PDF.

Usage:  .venv/bin/python validation/build.py
Output: validation/out/validation-kit.pdf
        validation/out/citizen-sheet.pdf
"""
from pathlib import Path

from weasyprint import HTML

BASE = Path(__file__).resolve().parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)

DOCS = {
    "validation-kit.html": "validation-kit.pdf",
    "citizen-sheet.html": "citizen-sheet.pdf",
}

for html_name, pdf_name in DOCS.items():
    html_path = BASE / html_name
    pdf_path = OUT / pdf_name
    HTML(filename=str(html_path)).write_pdf(str(pdf_path))
    print(f"wrote {pdf_path}")
