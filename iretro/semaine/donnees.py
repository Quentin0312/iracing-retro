"""Lecture des données d'une semaine de course pour le bilan de la semaine.

Seule porte d'entrée de la brique vers les fichiers des autres briques :
`course.json` et `circuit.json` (extraction, docs/format-course.md), `events.json` (événements
de ma course, docs/format-events.md),
`analyse.json` (analyse de performance, docs/format-analyse.md) et la
référence des virages du circuit (`circuits/<id>/decoupage.json`), tous lus
par `iretro.formats` (noms, versions, montée de version). Si le contenu de
l'un d'eux change, c'est le seul fichier de la brique à adapter. Ne dépend ni d'iRacing ni
des positions brutes, seulement de la bibliothèque standard.

Une **semaine** regroupe les courses d'une même semaine de saison
(`cles.week_end` = saison-semaine) sur le même circuit avec la même voiture
(`cles.combo`). Une course sans saison (course hors série) tombe dans sa
semaine d'iRacing (du mardi au lundi), nommée par sa semaine ISO.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from ..formats import ANALYSE, CIRCUIT, COURSE, DECOUPAGE, EVENTS
from ..season import season_week


@dataclass
class CourseSemaine:
    id: str
    dossier: Path
    manifeste: dict                  # course.json tel quel
    analyse: dict | None             # analyse.json, None s'il manque ou est d'une version inconnue
    circuit: dict | None             # circuit.json (tracé), s'il existe
    evenements: dict | None = None   # events.json : les événements de ma course, seule source des dépassements et erreurs
    fichiers: list[Path] = field(default_factory=list)

    @property
    def date(self) -> str:
        return self.manifeste.get("date") or ""


def combo_of(manifeste: dict) -> str:
    """« circuit-voiture » : ce qui est comparable d'une semaine à l'autre."""
    return (manifeste.get("cles") or {}).get("combo") or "{}-{}".format((manifeste.get("circuit") or {}).get("id"),
                                                                         (manifeste.get("voiture") or {}).get("id"))


def cle_semaine(manifeste: dict) -> str:
    """Clé de la semaine d'une course : « saison-semaine_circuit-voiture »."""
    week_end = (manifeste.get("cles") or {}).get("week_end")
    if not week_end or str(week_end).startswith(("None", "0-")):     # hors série : SeasonID 0, RaceWeek toujours 0
        try:
            # La semaine d'iRacing, du mardi au lundi comme partout dans l'appli : une course du lundi va avec
            # celles des jours d'avant. Nommée par la semaine ISO de son mardi.
            week = season_week(manifeste.get("date"))
            iso = dt.date.fromisoformat(week["start"] if week else (manifeste.get("date") or "")[:10]).isocalendar()
            week_end = f"{iso[0]}-W{iso[1]:02d}"
        except ValueError:
            week_end = "sans-date"
    return f"{week_end}_{combo_of(manifeste)}"


@dataclass(frozen=True)
class RaceSummary:
    """Ce que la liste des semaines montre d'une course, tiré de son seul course.json."""
    folder: str
    week: str                        # clé de sa semaine (cle_semaine)
    combo: str                       # « circuit-voiture » (combo_of)
    date: str
    track: str | None
    car: str | None
    category: str | None
    week_end: str | None


# course.json pèse lourd (tous les pilotes, tous les tours) et la liste des semaines les ouvre tous : avec
# 200 courses, une seconde à chaque affichage. On ne relit que ceux qui ont changé.
_summaries: dict[Path, tuple[tuple[int, int], RaceSummary | None]] = {}


def race_summary(dossier: Path) -> RaceSummary | None:
    """Le résumé d'une course ; None si course.json manque, n'est pas lisible ou est d'une version inconnue."""
    chemin = COURSE.path(dossier)
    try:
        etat = chemin.stat()             # avant la lecture : une écriture entre les deux fera relire
        version = (etat.st_mtime_ns, etat.st_size)
    except OSError:
        version = None                   # peut-être en train d'être remplacé : COURSE.read sait l'attendre
    connu = _summaries.get(chemin)
    if connu and connu[0] == version:
        return connu[1]
    m = COURSE.read(dossier)
    resume = None if m is None else RaceSummary(
        folder=Path(dossier).name, week=cle_semaine(m), combo=combo_of(m), date=m.get("date") or "",
        track=(m.get("circuit") or {}).get("nom_affiche"), car=(m.get("voiture") or {}).get("nom"),
        category=(m.get("serie") or {}).get("categorie"), week_end=(m.get("cles") or {}).get("week_end"))
    if version is not None and resume is not None:
        _summaries[chemin] = (version, resume)
    return resume


def lire_course(dossier: Path) -> CourseSemaine | None:
    """Lit une course ; None si course.json manque, n'est pas lisible ou est d'une version inconnue."""
    dossier = Path(dossier)
    manifeste = COURSE.read(dossier)
    if manifeste is None:
        return None
    fichiers = [COURSE.path(dossier)]
    analyse = None
    if ANALYSE.path(dossier).exists():
        fichiers.append(ANALYSE.path(dossier))     # même illisible : sa date compte pour « à jour ? »
        analyse = ANALYSE.read(dossier)
    circuit = CIRCUIT.read(dossier)
    if circuit:
        fichiers.append(CIRCUIT.path(dossier))
    evenements = None
    if EVENTS.path(dossier).exists():
        fichiers.append(EVENTS.path(dossier))
        evenements = EVENTS.read(dossier)
    return CourseSemaine(id=manifeste.get("id") or dossier.name, dossier=dossier, manifeste=manifeste,
                         analyse=analyse, circuit=circuit if circuit and circuit.get("points") else None,
                         evenements=evenements, fichiers=fichiers)


def dossiers_courses(racine: Path) -> list[Path]:
    return sorted(p.parent for p in (Path(racine) / "courses").glob(f"*/{COURSE.filename}"))


def summaries_by_week(racine: Path) -> dict[str, list[RaceSummary]]:
    """Toutes les semaines : {clé: [courses, de la plus ancienne à la plus récente]}."""
    out: dict[str, list[RaceSummary]] = {}
    for course in map(race_summary, dossiers_courses(racine)):
        if course is not None:
            out.setdefault(course.week, []).append(course)
    return {k: sorted(v, key=lambda c: (c.date, c.folder)) for k, v in sorted(out.items())}


def visits_by_combo(weeks: dict[str, list[RaceSummary]]) -> dict[str, list[list[RaceSummary]]]:
    """Mes visites de chaque circuit avec chaque voiture, tirées de mes semaines (`summaries_by_week`) :
    {combo: [courses de chaque visite]}, de la plus ancienne à la plus récente.

    Une visite réunit les séries : la même voiture au même endroit dans deux séries, la même semaine d'iRacing,
    fait deux semaines dans la liste, pas un retour."""
    out: dict[str, dict[str, list[RaceSummary]]] = {}
    for key, races in weeks.items():
        calendar = season_week(races[-1].date, races[-1].week_end)
        out.setdefault(races[-1].combo, {}).setdefault(calendar["start"] if calendar else key, []).extend(races)
    return {combo: sorted((sorted(races, key=lambda c: (c.date, c.folder)) for races in visits.values()),
                          key=lambda races: races[0].date) for combo, visits in out.items()}


def lister_semaines(racine: Path) -> dict[str, list[str]]:
    """Toutes les semaines : {clé: [dossiers des courses, de la plus ancienne à la plus récente]}."""
    return {k: [c.folder for c in v] for k, v in summaries_by_week(racine).items()}


def lire_semaine(racine: Path, cle: str) -> list[CourseSemaine]:
    """Les courses de la semaine `cle`, de la plus ancienne à la plus récente."""
    noms = lister_semaines(racine).get(cle) or []
    courses = [c for c in (lire_course(Path(racine) / "courses" / n) for n in noms) if c]
    return sorted(courses, key=lambda c: (c.date, c.id))


def reference_virages(racine: Path, circuit_id) -> tuple[dict | None, Path]:
    """Découpage de référence du circuit (circuits/<id>/decoupage.json), s'il existe."""
    chemin = Path(racine) / "circuits" / str(circuit_id) / DECOUPAGE.filename
    return DECOUPAGE.read(chemin), chemin
