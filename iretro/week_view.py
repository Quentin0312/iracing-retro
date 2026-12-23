"""Vue « La semaine » pour l'appli : le bilan de la semaine (`semaine.json`) et le tracé du circuit.

Comme `race_view`, elle ne lit les fichiers que par `iretro.formats` / `iretro.semaine` et ne modifie
rien : si `semaine.json` manque ou n'est plus à jour (une course de plus, une nouvelle analyse), le
bilan est recalculé en mémoire, sans être écrit. Contrat : docs/api.md, schéma docs/schemas/week-view.schema.json.
"""
from __future__ import annotations

from pathlib import Path

from . import semaine, weather
from .corner_names import corner_name
from .formats import CIRCUIT
from .season import season_week
from .semaine.donnees import lire_course

FORMAT = "iretro.week-view"
VERSION = "1.2"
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


def _weather(root: Path, doc: dict) -> dict:
    """La météo de chaque course de la semaine, par identifiant de course."""
    out = {}
    for race in (doc.get("evolution") or {}).get("courses") or []:
        course = lire_course(Path(root) / "courses" / race["course"])
        out[race["course"]] = weather.of_course(course.manifeste) if course else None
    return out


def build(root: Path, key: str) -> dict | None:
    """La vue de la semaine `key`, ou None si aucune course n'en fait partie."""
    doc = _doc(Path(root), key)
    if doc is None:
        return None
    circuit_id = ((doc.get("semaine") or {}).get("circuit") or {}).get("id")
    for corner in (doc.get("carte") or {}).get("virages") or []:
        corner["nom"] = corner_name(circuit_id, corner)
    return {"format": FORMAT, "version": VERSION, "key": key, "week": doc, "map": _map(Path(root), doc),
            "weather": _weather(Path(root), doc)}


def listing(root: Path) -> dict:
    """Les semaines connues, la plus récente d'abord : de quoi remplir le choix de la semaine."""
    weeks = []
    for key, names in semaine.lister(root).items():
        courses = [c for c in (lire_course(Path(root) / "courses" / n) for n in names) if c]
        if not courses:
            continue
        last = courses[-1].manifeste
        weeks.append({
            "key": key,
            "track": (last.get("circuit") or {}).get("nom_affiche"),
            "season_week": season_week(courses[-1].date, (last.get("cles") or {}).get("week_end")),
            "car": (last.get("voiture") or {}).get("nom"),
            "category": (last.get("serie") or {}).get("categorie"),
            "from": courses[0].date,
            "to": courses[-1].date,
            "races": len(courses),
        })
    weeks.sort(key=lambda w: w["to"] or "", reverse=True)
    return {"format": LIST_FORMAT, "version": VERSION, "weeks": weeks}
