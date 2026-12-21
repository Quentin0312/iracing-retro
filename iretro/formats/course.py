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
Index 1.2 : écart au meilleur tour en secondes, catégorie et vignette (page
« Mes courses »), null dans un index plus ancien.
"""
from __future__ import annotations

from .. import compat
from .core import Format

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
    return doc


COURSE = Format(name="iretro.course", version="1.4", filename="course.json", page="format-course.md",
                upgrade=_upgrade_course)
POSITIONS = Format(name="iretro.positions", version="1.1", filename="positions.json.gz",
                   page="format-course.md#positionsjsongz", compact=True, upgrade=_upgrade_iracing_block)
CIRCUIT = Format(name="iretro.circuit", version="1.1", filename="circuit.json", page="format-course.md#circuitjson",
                 upgrade=_upgrade_iracing_block)
INDEX = Format(name="iretro.index", version="1.2", filename="index.json", page="format-course.md#indexjson",
               upgrade=_upgrade_index)
