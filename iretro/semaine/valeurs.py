"""Petites lectures communes aux calculs de la semaine."""
from __future__ import annotations

import statistics


def mediane(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def ma_voiture(m: dict) -> dict:
    idx = (m.get("pilote") or {}).get("car_idx")
    return next((v for v in m.get("voitures") or [] if v.get("car_idx") == idx), {})
