#!/usr/bin/env python3
"""Render the demo annex to PDF.

Usage:  .venv/bin/python annex/build.py
Output: annex/out/annex-demo.pdf
"""
from pathlib import Path

from weasyprint import HTML

BASE = Path(__file__).resolve().parent
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)

html_path = BASE / "annex.html"
pdf_path = OUT / "annex-demo.pdf"

HTML(filename=str(html_path), base_url=str(BASE)).write_pdf(str(pdf_path))
print(f"wrote {pdf_path}")
