"""Données durables d'une course : docs/format-course.md.

Écrites par l'extraction (`iretro.course_data`), lues par l'analyse de
performance, le bilan de la semaine, la télémétrie et l'appli :
  course.json         COURSE     le manifeste de la course
  positions.json.gz   POSITIONS  la position de toutes les voitures
  circuit.json        CIRCUIT    le tracé reconstitué du circuit
  courses/index.json  INDEX      la liste de toutes les courses

Versions 1.1 (course, positions, index, circuit) : bloc « iracing », la
version du simulateur qui a produit les données. Les fichiers 1.0 sont
complétés à la lecture, sans être réécrits. course.json 1.2 : tour inachevé
de chaque voiture (`unfinished_lap`), null dans un fichier plus ancien.
course.json 1.3 : chaque tour dit d'où vient son « propre » (`clean_source` :
verdict d'iRacing, son meilleur tour ou le replay) et les incidents qu'iRacing
y a notés (`incident_events`) ; null dans un fichier plus ancien.
course.json 1.4 : chaque moment renvoie à son événement d'events.json (`event_id`, comme
moments.json 1.3) ; null dans un fichier plus ancien.
course.json 1.5 : mêmes champs, valeurs corrigées (place à l'arrivée, points d'incident null quand
le replay ne les donne pas) ; un fichier plus ancien se réécrit depuis la trace.
course.json 1.6 : mêmes champs, valeurs corrigées (le tour de formation d'un départ lancé ne compte
plus : numéros de tour, tours, place à l'arrivée, distances de positions.json.gz).
course.json 1.7 : mêmes champs, valeurs corrigées (voiture qui disparaît un instant : son tour de
formation retiré une seule fois, son heure de damier et sa place retrouvées).
course.json 1.8 : ciel pendant la course (`conditions.sky`), null dans un fichier plus ancien.
course.json 1.9 : mêmes champs, valeurs corrigées (course quittée avant la fin : plus de drapeau à damier ni
d'arrivée inventés, place à l'arrivée selon la règle d'iRacing).
course.json 1.10 : vent, pluie et état de la piste mesurés pendant la course (`conditions.measured_*`,
`wet_track_pct`), null dans un fichier plus ancien ; les moyennes de l'air et de la piste, et le ciel, ne
comptent plus que ma course.
course.json 1.11 : mêmes champs, valeurs corrigées (mes tours propres jugés par le compteur d'incidents de ma
télémétrie quand le verdict d'iRacing manque, `clean_source` : « telemetry » ; partants de toutes les classes).
course.json 1.12 : mêmes champs, valeurs corrigées (un moment filmé retrouve la même scène, pas celle qui a pris son
numéro depuis : `retenu`, `id` et `clip` des moments).
course.json 1.13 : trous du replay (`videos.course_entiere.time_jumps`, comme dans course_entiere.json 1.3) ; `[]` dans un
fichier plus ancien.
Index 1.2 : écart au meilleur tour en secondes, catégorie et vignette (page
« Mes courses »), null dans un index plus ancien. Index 1.3 : saison et semaine de course
(`season_week`), recalculées à chaque lecture depuis la date.
"""
from __future__ import annotations

from .. import compat
from ..season import season_week
from .core import Format
from .full_race import video_time

# Types des moments de course.json qui sont mes fautes (vocabulaire du 20/12, spec de l'appli) :
# erreur = je perds du temps seul, sortie de piste, incident = contact ou dégâts. La détection peut
# requalifier l'un en l'autre : c'est un même événement pour qui les relit.
MY_FAULTS = ("incident", "sortie_piste", "erreur")


def _upgrade_course(doc: dict) -> dict:
    # 1.0 → 1.1 : bloc « iracing », reconstitué depuis la version du simulateur
    # que les fichiers 1.0 notaient déjà dans session.version_simulateur
    if not isinstance(doc.get("iracing"), dict):
        v = compat.get(doc, "session", "version_simulateur")
        doc["iracing"] = compat.merge_info({"version": v, "source": "WeekendInfo" if v else None})
    # 1.1 → 1.2 : tour inachevé de chaque voiture, inconnu avant (null)
    for car in compat.as_list(doc.get("voitures")):
        if isinstance(car, dict):
            car.setdefault("unfinished_lap", None)
            # 1.2 → 1.3 : origine du « propre » et incidents notés par iRacing, inconnus avant
            for lap in compat.as_list(car.get("tours")):
                if isinstance(lap, dict):
                    lap.setdefault("incident_events", None)
                    lap.setdefault("clean_source", None)
    # 1.2 → 1.3 : fichier du verdict d'iRacing
    if isinstance(doc.get("fichiers"), dict):
        doc["fichiers"].setdefault("iracing_laps", None)
    # 1.3 → 1.4 : événement d'events.json de chaque moment, inconnu avant
    for m in compat.as_list(doc.get("moments")):
        if isinstance(m, dict):
            m.setdefault("event_id", None)
    # 1.7 → 1.8 : ciel pendant la course ; 1.9 → 1.10 : vent, pluie et état de la piste ; inconnus avant
    if isinstance(doc.get("conditions"), dict):
        for key in ("sky", "measured_wind_ms", "measured_wind_from_deg", "measured_rain_pct", "wet_track_pct"):
            doc["conditions"].setdefault(key, None)
    # 1.12 → 1.13 : trous du replay, aucun de connu
    if film := compat.get(doc, "videos", "course_entiere"):
        film.setdefault("time_jumps", [])
    return doc


def _upgrade_iracing_block(doc: dict) -> dict:
    # 1.0 → 1.1 : version d'iRacing non notée, toujours les mêmes clés
    if not isinstance(doc.get("iracing"), dict):
        doc["iracing"] = compat.merge_info()
    return doc


def _upgrade_index(doc: dict) -> dict:
    # 1.0 → 1.1 : bloc « iracing » ; 1.1 → 1.2 : écart au meilleur tour de ma classe en secondes,
    # catégorie et vignette, inconnus jusqu'à la prochaine extraction, qui reconstruit tout l'index
    for e in compat.as_list(doc.get("courses")):
        if isinstance(e, dict):
            e.setdefault("iracing", None)
            e.setdefault("ecart_meilleur_tour_s", None)
            e.setdefault("categorie", None)
            e.setdefault("vignette", None)
            # 1.3 : calculée ici même pour un index à jour, le calendrier d'iRacing peut avoir été corrigé
            e["season_week"] = season_week(e.get("date"), compat.get(e, "cles", "week_end"))
    return doc


COURSE = Format(name="iretro.course", version="1.13", filename="course.json", page="format-course.md",
                upgrade=_upgrade_course)
POSITIONS = Format(name="iretro.positions", version="1.1", filename="positions.json.gz",
                   page="format-course.md#positionsjsongz", compact=True, upgrade=_upgrade_iracing_block)
CIRCUIT = Format(name="iretro.circuit", version="1.1", filename="circuit.json", page="format-course.md#circuitjson",
                 upgrade=_upgrade_iracing_block)
INDEX = Format(name="iretro.index", version="1.3", filename="index.json", page="format-course.md#indexjson",
               upgrade=_upgrade_index)


# ---------------------------------------------------------------- vidéos d'une course
# Où voir un instant de la course, d'après les vidéos que course.json déclare (`videos`, `clips`) :
# lu par l'analyse de performance, le bilan de la semaine et la télémétrie.

def time_jumps(course: dict) -> list[dict]:
    """Les trous du replay de cette course : ses vidéos n'ont pas ces instants (`video_time`)."""
    return ((course.get("videos") or {}).get("course_entiere") or {}).get("time_jumps") or []


def video_sources(course: dict) -> list[dict]:
    """Vidéos brutes, la plage de temps de session qu'elles montrent (`debut`, `fin`), le temps de
    session de leur première image (`origine`, d'où se compte l'instant dans le fichier) et les trous du replay (`jumps`)."""
    out, jumps = [], time_jumps(course)
    ce = (course.get("videos") or {}).get("course_entiere") or {}
    for seg in ce.get("segments") or ([ce] if ce.get("fichier") else []):
        if seg.get("fichier") and seg.get("video_debut_s") is not None:
            out.append({"source": "course_entiere", "id": None, "fichier": seg["fichier"],
                        "debut": seg["video_debut_s"], "fin": seg.get("video_fin_s") or float("inf"),
                        "origine": seg["video_debut_s"], "jumps": jumps})
    for c in course.get("clips") or []:
        if c.get("fichier") and c.get("video_debut_s") is not None and c.get("debut_s") is not None \
                and c.get("fin_s") is not None:
            # Un clip montre son passage, de sa première image (ou de son début) à sa fin : la capture
            # d'un clip s'arrête à sa fin. Découpé dans la course entière (prise unique), son fichier
            # commence bien avant lui : seul le clip compte, l'instant se compte depuis la 1re image.
            out.append({"source": "clip", "id": c["id"], "fichier": c["fichier"],
                        "debut": max(c["video_debut_s"], c["debut_s"]), "fin": c["fin_s"],
                        "origine": c["video_debut_s"], "jumps": jumps})
    return out


def videos_covering(sources: list[dict], start: float, end: float) -> list[dict]:
    """Où voir un passage : chaque vidéo qui le contient en entier, et l'instant dans la vidéo."""
    def at(s, t):
        return round(float(video_time(t, s["origine"], s["jumps"])), 3)
    return [{"source": s["source"], "id": s["id"], "fichier": s["fichier"], "debut_video_s": at(s, start), "fin_video_s": at(s, end)}
            for s in sources if s["debut"] <= start and end <= s["fin"]]
