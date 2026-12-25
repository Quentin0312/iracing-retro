"""Les repères d'une voiture, course après course : ceux qui servent quand une course ne suffit pas à les donner.

Rien n'est gardé à part : chaque `pilotage.json` porte les repères mesurés sur sa course (`car`), et ce module relit ceux
de mes autres courses avec la même voiture. Tout se recalcule donc depuis les fichiers gardés, sans chiffre entré à la
main, et une voiture dont iRacing change la physique se relit sur ses courses d'après le changement dès qu'il y en a une.

La course garde toujours le dernier mot. À l'examen (docs/connaissances-appliquees.md), ses propres mesures font mieux que
celles d'une autre course, même en deux tours, et bien mieux que celles d'un genre de voiture : pas de repères par genre.
"""
from __future__ import annotations

import statistics
from functools import lru_cache
from pathlib import Path

from ..formats import DRIVING
from ..values import rounded
from .car import AXLES, ENOUGH_SAMPLES

MAX_RACES = 5       # les plus récentes suffisent


def _median(refs: list[dict]) -> dict:
    out = {k: statistics.median(r[k] for r in refs) for k in refs[0] if k not in AXLES and k != "aero_source"}
    for axle in AXLES:      # seules comptent les courses où l'essieu a montré sa limite, s'il y en a
        seen = [r[axle] for r in refs if r[axle]["limit_seen"]]
        sides = seen or [r[axle] for r in refs]
        out[axle] = {k: statistics.median(x[k] for x in sides) for k in sides[0] if k != "limit_seen"} | {"limit_seen": bool(seen)}
    return out | {"aero_source": refs[0]["aero_source"]}


@lru_cache(maxsize=1000)
def _car_of(path: Path, _written: int) -> dict:
    """`car` d'un pilotage.json à la version courante ; lu une fois, le lot le demande pour chaque course."""
    return (DRIVING.read(path.parent).get("car") or {}) if DRIVING.up_to_date(path.parent, []) else {}


def from_other_races(root: Path, vehicle: dict, race: str) -> tuple[dict, list[str]] | None:
    """(repères médians, courses d'où ils viennent) de la même voiture. De préférence à la même version de sa physique, puis
    avec l'appui lu sur la hauteur de caisse. Un fichier d'une version plus ancienne sera refait : il ne prête rien d'ici là."""
    if vehicle.get("id") is None:
        return None
    found = []
    for path in sorted(Path(root).glob(f"courses/*/{DRIVING.filename}")):
        car = _car_of(path, path.stat().st_mtime_ns) if path.parent.name != race else {}
        if (car.get("source") == "race" and (car.get("vehicle") or {}).get("id") == vehicle["id"]
                and car["measured"]["samples"] >= ENOUGH_SAMPLES):
            found.append((car["vehicle"].get("version"), path.stat().st_mtime, path.parent.name, car["measured"]))
    if not found:
        return None
    found = [x for x in found if x[0] == vehicle.get("version")] or found
    found = [x for x in found if x[3]["aero_source"] == "ride height"] or found
    kept = sorted(found, key=lambda x: x[1])[-MAX_RACES:]
    return _median([x[3] for x in kept]), [x[2] for x in kept]


def complete(root: Path, vehicle: dict, race: str, measured: dict | None) -> tuple[dict | None, str | None, list[str]]:
    """(repères à employer, d'où ils viennent, courses qui ont prêté) à partir de ceux que la course a donnés. Course trop
    courte : ceux de mes autres courses s'il y en a, sinon les siens quand même. Un essieu resté loin de sa limite reprend
    son pneu à mes autres courses, si l'une d'elles l'a montré."""
    short = not measured or measured["samples"] < ENOUGH_SAMPLES
    blind = [axle for axle in AXLES if measured and not measured[axle]["limit_seen"]]
    others = from_other_races(root, vehicle, race) if short or blind else None
    if others and short:
        return others[0], "other races", others[1]
    lent = {}
    for axle in blind if others else []:
        own, other = measured[axle], others[0][axle]
        if other["limit_seen"]:         # mon ordinaire reste celui de cette course, compté sur le pneu repris
            scale = own["full_deg"] / other["full_deg"]
            lent[axle] = {**own, "full_deg": other["full_deg"], "grip_g": other["grip_g"],
                          **{k: rounded(own[k] * scale, 3) for k in ("usual", "usual_p90")}}
    return measured and {**measured, **lent}, "race" if measured else None, others[1] if lent else []
