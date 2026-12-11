"""Repair cost range from the rate card. Never returns a single quote."""
from __future__ import annotations

import json
from functools import lru_cache

from ..config import RATE_CARD_PATH


@lru_cache(maxsize=1)
def card() -> dict:
    return json.loads(RATE_CARD_PATH.read_text(encoding="utf-8"))


def _round100(value: float) -> int:
    return int(round(value / 100.0) * 100)


def compute_cost(area_m2: float | None, severity: str) -> dict | None:
    if area_m2 is None:
        return None

    c = card()
    items_cfg = c["items"]
    min_area = float(c.get("severity_min_area_m2", {}).get(severity, 0.0))
    patch_area = round(max(area_m2, min_area) * 1.15, 3)

    dismantle = round(area_m2 * items_cfg["dismantle_asphalt_per_m2"])
    patch = round(patch_area * items_cfg["patch_repair_50mm_per_m2"])
    tack = round(patch_area * items_cfg["tack_coat_per_m2"])
    traffic = int(items_cfg["traffic_management_lump"])
    subtotal = dismantle + patch + tack + traffic

    overhead_pct = float(c.get("overhead_pct", 15))
    contingency_pct = float(c.get("contingency_pct", 20))
    overhead = round(subtotal * overhead_pct / 100.0)
    contingency = round(subtotal * contingency_pct / 100.0)
    total = subtotal + overhead + contingency

    low_factor = float(c.get("range_low_factor", 0.85))
    high_factor = float(c.get("range_high_factor", 1.40))
    total_low = _round100(total * low_factor)
    total_high = _round100(total * high_factor)
    if total_high <= total_low:
        total_high = total_low + 200

    return {
        "currency": "PKR",
        "rate_card": f"{c.get('province', 'Punjab')} {c.get('system', 'C&W MRS')} {c.get('fiscal_year', '')}".strip(),
        "rates_status": c.get("status", "placeholder"),
        "rate_source_url": c.get("source_url", ""),
        "rate_verified_on": c.get("verified_on", ""),
        "rate_verified_by": c.get("verified_by", ""),
        "patch_area_m2": patch_area,
        "items": [
            {
                "item": "Dismantling failed asphalt",
                "basis": "Measured defect area",
                "qty": round(area_m2, 3),
                "unit": "m²",
                "rate_pkr": items_cfg["dismantle_asphalt_per_m2"],
                "amount_pkr": dismantle,
            },
            {
                "item": "Patch repair, 50 mm composite",
                "basis": "Area × 1.15 square-up",
                "qty": patch_area,
                "unit": "m²",
                "rate_pkr": items_cfg["patch_repair_50mm_per_m2"],
                "amount_pkr": patch,
            },
            {
                "item": "Tack coat",
                "basis": "Patch area",
                "qty": patch_area,
                "unit": "m²",
                "rate_pkr": items_cfg["tack_coat_per_m2"],
                "amount_pkr": tack,
            },
            {
                "item": "Traffic management",
                "basis": "Lump sum, minor works",
                "qty": 1,
                "unit": "ls",
                "rate_pkr": traffic,
                "amount_pkr": traffic,
            },
        ],
        "subtotal_pkr": subtotal,
        "overhead_pct": int(overhead_pct),
        "overhead_pkr": overhead,
        "contingency_pct": int(contingency_pct),
        "contingency_pkr": contingency,
        "total_pkr": total,
        "total_low_pkr": total_low,
        "total_high_pkr": total_high,
        "low_factor_pct": round((low_factor - 1) * 100),
        "high_factor_pct": round((high_factor - 1) * 100),
    }
