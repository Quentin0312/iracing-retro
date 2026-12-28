"""Vue « La semaine » pour l'appli : le bilan de la semaine (`semaine.json`) et le tracé du circuit ; ou celui
de toutes mes semaines sur ce circuit avec cette voiture, quand j'y reviens (`semaine/visits.py`).

Comme `race_view`, elle ne lit les fichiers que par `iretro.formats` / `iretro.semaine` et ne modifie
rien : si `semaine.json` manque ou n'est plus à jour (une course de plus, une nouvelle analyse), le
bilan est recalculé en mémoire, sans être écrit. Contrat : docs/api.md, schéma docs/schemas/week-view.schema.json.
"""
from __future__ import annotations

from pathlib import Path

from . import pace, semaine, weather
from .corner_names import corner_name
from .formats import CIRCUIT
from .season import season_week
from .semaine.donnees import lire_course, summaries_by_week, visits_by_combo
from .semaine.visits import gather

FORMAT = "iretro.week-view"
VERSION = "1.5"
LIST_FORMAT = "iretro.week-list"


def _doc(root: Path, key: str) -> dict | None:
    if key not in semaine.lister(root):
        return None
    if semaine.a_jour(root, key):
        doc = semaine.charger(root, key)
        if doc is not None:
            return doc
    return semaine.calculer(root, key, ecrire=False)


def _map(root: Path, doc: dict) -> dict | None:
    """Le tracé du circuit (`carte.trace`, chemin relatif à iRacingRetro/), ou None."""
    rel = (doc.get("carte") or {}).get("trace")
    if not rel:
        return None
    circuit = CIRCUIT.read((Path(root) / rel).parent)
    return {"points": circuit["points"]} if circuit and circuit.get("points") else None


def _by_race(root: Path, doc: dict) -> dict:
    """La météo et mes places (au rythme, à l'arrivée) de chaque course de la semaine, par identifiant de course."""
    conditions, places = {}, {}
    for race in (doc.get("evolution") or {}).get("courses") or []:
        course = lire_course(Path(root) / "courses" / race["course"])
        conditions[race["course"]] = weather.of_course(course.manifeste) if course else None
        places[race["course"]] = pace.places(course.manifeste) if course else None
    return {"weather": conditions, "places": places}


def build(root: Path, key: str) -> dict | None:
    """La vue de la semaine `key`, ou de toutes mes semaines sur un circuit avec une voiture (`key` : leur `combo` dans
    la liste) ; None si aucune course n'en fait partie, ou si je ne suis pas revenu sur ce circuit."""
    doc, visits = _doc(Path(root), key), None
    if doc is None:
        gathered = gather(Path(root), key)
        if gathered is None:
            return None
        doc, visits = gathered["week"], gathered["visits"]
    circuit_id = ((doc.get("semaine") or {}).get("circuit") or {}).get("id")
    for corner in (doc.get("carte") or {}).get("virages") or []:
        corner["nom"] = corner_name(circuit_id, corner)
    return {"format": FORMAT, "version": VERSION, "key": key, "week": doc, "visits": visits, "map": _map(Path(root), doc),
            **_by_race(Path(root), doc)}


def listing(root: Path) -> dict:
    """Les semaines connues, la plus récente d'abord : de quoi remplir le choix de la semaine."""
    weeks = []
    summaries = summaries_by_week(root)
    visits = visits_by_combo(summaries)
    for key, courses in summaries.items():
        last = courses[-1]
        weeks.append({
            "key": key,
            "track": last.track,
            "season_week": season_week(last.date, last.week_end),
            "car": last.car,
            "category": last.category,
            "from": courses[0].date,
            "to": last.date,
            "races": len(courses),
            "combo": last.combo,
            "visits": len(visits[last.combo]),
        })
    weeks.sort(key=lambda w: w["to"] or "", reverse=True)
    return {"format": LIST_FORMAT, "version": VERSION, "weeks": weeks}
