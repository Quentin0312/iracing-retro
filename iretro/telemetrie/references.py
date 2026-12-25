"""Les repères d'une voiture, course après course : ceux qui servent quand une course est trop courte pour les donner.

Rien n'est gardé à part : chaque `pilotage.json` porte les repères mesurés sur sa course (`car`), et ce module relit ceux
de mes autres courses avec la même voiture. Tout se recalcule donc depuis les fichiers gardés, sans chiffre entré à la
main, et une voiture dont iRacing change la physique se relit sur ses courses d'après le changement dès qu'il y en a une.

La course garde toujours le dernier mot. À l'examen (docs/connaissances-appliquees.md), ses propres mesures font mieux que
celles d'une autre course, même en deux tours, et bien mieux que celles d'un genre de voiture : pas de repères par genre.
"""
from __future__ import annotations

import statistics
from pathlib import Path

from ..formats import DRIVING
from .car import AXLES, ENOUGH_SAMPLES

MAX_RACES = 5       # les plus récentes suffisent


def _median(refs: list[dict]) -> dict:
    out = {k: statistics.median(r[k] for r in refs) for k in refs[0] if k not in AXLES}
    for axle in AXLES:      # seules comptent les courses où l'essieu a montré sa limite, s'il y en a
        seen = [r[axle] for r in refs if r[axle]["limit_seen"]]
        sides = seen or [r[axle] for r in refs]
        out[axle] = {k: statistics.median(x[k] for x in sides) for k in sides[0] if k != "limit_seen"} | {"limit_seen": bool(seen)}
    return out


def from_other_races(root: Path, vehicle: dict, race: str) -> tuple[dict, list[str]] | None:
    """(repères médians, courses d'où ils viennent) de la même voiture, à la même version de sa physique si possible."""
    if vehicle.get("id") is None:
        return None
    found = []
    for path in sorted(Path(root).glob(f"courses/*/{DRIVING.filename}")):
        doc = DRIVING.read(path.parent) if path.parent.name != race else None
        car = (doc or {}).get("car") or {}
        if (car.get("source") == "race" and (car.get("vehicle") or {}).get("id") == vehicle["id"]
                and car["measured"]["samples"] >= ENOUGH_SAMPLES):
            found.append((car["vehicle"].get("version") == vehicle.get("version"), path.stat().st_mtime, path.parent.name, car["measured"]))
    if not found:
        return None
    same = [x for x in found if x[0]] or found
    kept = sorted(same, key=lambda x: x[1])[-MAX_RACES:]
    return _median([x[3] for x in kept]), [x[2] for x in kept]
