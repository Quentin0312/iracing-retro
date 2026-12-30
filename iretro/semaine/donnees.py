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

Une course rejointe après une coupure tient dans deux replays, donc deux dossiers : les passages, dépassements et
moments des deux comptent, mais elle reste **une** course partout où l'on compte course par course (`one_per_race`).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Hashable
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..course_data import join_parts
from ..formats import ANALYSE, CIRCUIT, COURSE, DECOUPAGE, EVENTS, is_filmed
from ..same_race import race_key
from ..season import season_week
from .valeurs import ma_voiture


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

    @property
    def race(self) -> Hashable:
        """La course courue : la même pour ses deux replays (`iretro.same_race`)."""
        return race_key(self.manifeste) or self.id

    @property
    def my_laps(self) -> set[int]:
        return {t["n"] for t in ma_voiture(self.manifeste).get("tours") or [] if t.get("temps_s")}

    @property
    def shows_s(self) -> tuple[float, float]:
        """Ce que ce replay montre de la course, en temps de session."""
        chrono = self.manifeste.get("chrono") or {}
        return chrono.get("depart_s") or 0.0, chrono.get("fin_trace_s") or float("inf")

    def repeats(self, other: CourseSemaine) -> bool:
        """Ce replay est celui d'une course que `other` raconte déjà : mêmes instants, aucun tour à moi de plus. Rejointe
        après une coupure, chaque replay en montre un autre morceau, même sans un tour entier."""
        (begin, end), (other_begin, other_end) = self.shows_s, other.shows_s
        return self.race == other.race and self.my_laps <= other.my_laps and begin < other_end and other_begin < end

    def without(self, laps: set[int]) -> CourseSemaine:
        """Ce replay sans ces tours à moi, leurs passages ni leurs événements."""
        def rest(items, key):
            return [x for x in items or [] if x.get(key) not in laps]
        me = ma_voiture(self.manifeste)
        cars = [{**car, "tours": rest(car.get("tours"), "n")} if car is me else car for car in self.manifeste["voitures"]]
        return replace(self, manifeste={**self.manifeste, "voitures": cars},
                       analyse=self.analyse and {**self.analyse, "passages": rest(self.analyse.get("passages"), "tour")},
                       evenements=self.evenements and {**self.evenements, "events": rest(self.evenements.get("events"), "lap")})


def cle_semaine(manifeste: dict) -> str:
    """Clé de la semaine d'une course : « saison-semaine_circuit-voiture »."""
    cles = manifeste.get("cles") or {}
    combo = cles.get("combo") or "{}-{}".format((manifeste.get("circuit") or {}).get("id"),
                                                 (manifeste.get("voiture") or {}).get("id"))
    week_end = cles.get("week_end")
    if not week_end or str(week_end).startswith(("None", "0-")):     # hors série : SeasonID 0, RaceWeek toujours 0
        try:
            # La semaine d'iRacing, du mardi au lundi comme partout dans l'appli : une course du lundi va avec
            # celles des jours d'avant. Nommée par la semaine ISO de son mardi.
            week = season_week(manifeste.get("date"))
            iso = dt.date.fromisoformat(week["start"] if week else (manifeste.get("date") or "")[:10]).isocalendar()
            week_end = f"{iso[0]}-W{iso[1]:02d}"
        except ValueError:
            week_end = "sans-date"
    return f"{week_end}_{combo}"


@dataclass(frozen=True)
class RaceSummary:
    """Ce que la liste des semaines montre d'une course, tiré de son seul course.json."""
    folder: str
    race: Hashable                   # la course courue (CourseSemaine.race)
    week: str                        # clé de sa semaine (cle_semaine)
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
        folder=Path(dossier).name, race=race_key(m) or Path(dossier).name, week=cle_semaine(m), date=m.get("date") or "",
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


def lister_semaines(racine: Path) -> dict[str, list[str]]:
    """Toutes les semaines : {clé: [dossiers des courses, de la plus ancienne à la plus récente]}."""
    return {k: [c.folder for c in v] for k, v in summaries_by_week(racine).items()}


def lire_semaine(racine: Path, cle: str) -> list[CourseSemaine]:
    """Les courses de la semaine `cle`, de la plus ancienne à la plus récente (`told_once`)."""
    noms = lister_semaines(racine).get(cle) or []
    return told_once([c for c in (lire_course(Path(racine) / "courses" / n) for n in noms) if c])


def told_once(courses: list[CourseSemaine]) -> list[CourseSemaine]:
    """Ces courses, de la plus ancienne à la plus récente. D'une course gardée dans plusieurs replays, chaque tour n'est
    raconté qu'une fois, par le replay le plus complet, à égalité par celui qui est filmé, puis par celui qui va le
    plus loin ; un replay qui n'apprend rien de plus n'y est pas."""
    kept: list[CourseSemaine] = []
    teller: dict[tuple[Hashable, int], str] = {}
    for c in sorted(courses, key=lambda c: (len(c.my_laps), is_filmed(c.dossier), c.shows_s[1]), reverse=True):
        if not any(c.repeats(other) for other in kept):
            kept.append(c)
            for n in c.my_laps:
                teller.setdefault((c.race, n), c.id)
    told = {c.id: {n for (race, n), name in teller.items() if race == c.race and name != c.id} for c in kept}
    return sorted((c.without(told[c.id]) if told[c.id] else c for c in kept), key=lambda c: (c.date, c.id))


def one_per_race(courses: list[CourseSemaine]) -> list[CourseSemaine]:
    """Une entrée par course courue, dans l'ordre. Celle qui tient dans deux replays garde l'identifiant et l'analyse du
    dernier, avec les tours et les résultats de toute la course."""
    parts: dict[Hashable, list[CourseSemaine]] = {}
    for c in courses:
        parts.setdefault(c.race, []).append(c)
    for replays in parts.values():
        replays.sort(key=lambda c: c.shows_s[1])
    return [replays[0] if len(replays) == 1 else
            replace(replays[-1], manifeste=join_parts([c.manifeste for c in replays])) for replays in parts.values()]


def reference_virages(racine: Path, circuit_id) -> tuple[dict | None, Path]:
    """Découpage de référence du circuit (circuits/<id>/decoupage.json), s'il existe."""
    chemin = Path(racine) / "circuits" / str(circuit_id) / DECOUPAGE.filename
    return DECOUPAGE.read(chemin), chemin
