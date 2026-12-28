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

MAX_RACES = 5                           # les plus récentes suffisent
PART_OF_RACE = "part of the race"       # la piste a changé en pleine course
WET_RACE = "wet race"                   # elle était mouillée : la course se juge mieux sur elle-même que sur une autre, même mouillée
ALONE = (PART_OF_RACE, WET_RACE)        # ni prêtés, ni complétés


@lru_cache(maxsize=1000)
def _car_of(path: Path, _written: int) -> dict:
    """`car` d'un pilotage.json à la version courante ; lu une fois, le lot le demande pour chaque course."""
    return (DRIVING.read(path.parent).get("car") or {}) if DRIVING.up_to_date(path.parent, []) else {}


def _others(root: Path, vehicle: dict, race: str, same_physics: bool) -> list[tuple[str, dict]]:
    """(course, repères) de mes autres courses avec la voiture, de la plus ancienne mesure à la plus récente. Un fichier d'une
    version plus ancienne sera refait : il ne prête rien d'ici là. Aucune à la même version de la physique : les autres, faute
    de mieux, sauf avec `same_physics`."""
    if vehicle.get("id") is None:
        return []
    found = []
    for path in sorted(Path(root).glob(f"courses/*/{DRIVING.filename}")):
        written = path.stat().st_mtime_ns
        car = _car_of(path, written) if path.parent.name != race else {}
        if (car.get("source") == "race" and (car.get("vehicle") or {}).get("id") == vehicle["id"]
                and car["measured"]["samples"] >= ENOUGH_SAMPLES):
            found.append((car["vehicle"].get("version") == vehicle.get("version"), written, path.parent.name, car["measured"]))
    same = [x for x in found if x[0]]
    return [x[2:] for x in sorted(same if same or same_physics else found, key=lambda x: x[1])]


def _lenders(root: Path, vehicle: dict, race: str, own: dict | None) -> dict[str, list[tuple[str, dict]]]:
    """{essieu à emprunter: courses qui peuvent le prêter}. `own` : les repères que la course a donnés elle-même.
    Course trop courte : les deux essieux. Sinon, seulement celui qui est resté loin de sa limite, à une course qui l'a montrée
    et qui a lu l'appui de la même façon : une adhérence ne vaut qu'avec l'appui dont elle sort."""
    short = not own or own["samples"] < ENOUGH_SAMPLES
    blind = AXLES if short else [axle for axle in AXLES if not own[axle]["limit_seen"]]
    others = _others(root, vehicle, race, same_physics=bool(own)) if blind else []
    source = "ride height" if short else own["aero_source"]
    read = [x for x in others if x[1]["aero_source"] == source] or (others if short else [])
    out = {}
    for axle in blind:
        seen = [x for x in read if x[1][axle]["limit_seen"]]
        if seen or short and read:
            out[axle] = seen or read
    return out


def _median(refs: list[dict], keys) -> dict:
    return {k: statistics.median(r[k] for r in refs) for k in keys}


def complete(root: Path, vehicle: dict, race: str, own: dict | None) -> tuple[dict | None, str | None, list[str]]:
    """(repères à employer, d'où ils viennent, courses qui ont prêté). Course trop courte : ceux de mes autres courses s'il y
    en a, sinon les siens quand même. Un essieu resté loin de sa limite reprend son pneu à celles qui l'ont montrée."""
    lenders = {axle: found[-MAX_RACES:] for axle, found in _lenders(root, vehicle, race, own).items()}
    races = {name: refs for found in lenders.values() for name, refs in found}
    if not races:
        return own, "race" if own else None, []
    if not own or own["samples"] < ENOUGH_SAMPLES:
        whole = list(races.values())
        out = _median(whole, ("rear_axle_m", "steering_ratio", "aero_per_ms2", "samples")) | {"aero_source": whole[0]["aero_source"]}
        for axle, found in lenders.items():
            sides = [refs[axle] for _, refs in found]
            out[axle] = {**_median(sides, [k for k in sides[0] if k != "limit_seen"]), "limit_seen": sides[0]["limit_seen"]}
        return out, "other races", sorted(races)
    out = dict(own)
    for axle, found in lenders.items():         # mon ordinaire reste celui de cette course, compté sur le pneu repris
        tyre = _median([refs[axle] for _, refs in found], ("full_deg", "grip_g"))
        scale = own[axle]["full_deg"] / tyre["full_deg"]
        out[axle] = {**own[axle], **tyre, **{k: rounded(own[axle][k] * scale, 3) for k in ("usual", "usual_p90")}}
    return out, "race", sorted(races)


def settled(root: Path, vehicle: dict, race: str, own: dict | None, races: list[str]) -> bool:
    """Les courses qui ont prêté (`races`) peuvent toujours le faire, et aucune autre ne manque. Au-delà de `MAX_RACES`, une
    course de plus ne change rien : sinon chaque nouvelle course referait toutes les précédentes."""
    lenders = [{name for name, _ in found} for found in _lenders(root, vehicle, race, own).values()]
    return (set(races) <= set().union(*lenders)
            and all(len(names & set(races)) >= min(MAX_RACES, len(names)) for names in lenders))
