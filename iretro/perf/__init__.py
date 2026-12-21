"""Analyse de performance d'une course : brique indépendante, sans interface.

Lit les données déjà extraites d'une course (course.json, positions.json.gz,
circuit.json, écrits par `iretro.course_data`) et écrit `analyse.json` dans le
même dossier : découpage du circuit en virages, temps par virage et par tour,
tour théorique (meilleurs passages), régularité, comparaison virage par virage
aux autres pilotes de ma classe, et chaque passage dans chaque virage avec
l'instant où le revoir dans les vidéos brutes. Format : docs/format-analyse.md.

Ne dépend ni d'iRacing ni de la trace brute, seulement de la bibliothèque
standard de Python : tourne sous Windows et Linux.

    from iretro import perf
    doc = perf.analyser_dossier("iRacingRetro/courses/<course>")   # calcule et écrit analyse.json
    doc = perf.charger("iRacingRetro/courses/<course>")            # relit analyse.json

En ligne de commande : python -m iretro.perf --help
"""
from __future__ import annotations

from pathlib import Path

from ..formats import ANALYSE, COURSE, POSITIONS, CIRCUIT
from . import decoupage
from .analyse import analyser
from .donnees import charger as charger_donnees

FORMAT, VERSION, FICHIER = ANALYSE.name, ANALYSE.version, ANALYSE.filename

__all__ = ["FORMAT", "VERSION", "FICHIER", "analyser_dossier", "charger", "a_jour", "racine_de"]


def racine_de(dossier: Path) -> Path:
    """Racine iRacingRetro/ d'un dossier de course (iRacingRetro/courses/<course>/)."""
    return Path(dossier).resolve().parent.parent


def _reference(dossier: Path, racine: Path | None) -> Path | None:
    c = COURSE.read(dossier)
    if c is None:
        return None
    return decoupage.chemin_reference(racine or racine_de(dossier), (c.get("circuit") or {}).get("id"))


def a_jour(dossier: Path, racine: Path | None = None) -> bool:
    """analyse.json existe, est de la version actuelle du format (sinon des
    champs manquent) et est plus récent que tout ce dont il est tiré."""
    dossier = Path(dossier)
    doc = charger(dossier)
    if doc is None or doc.get("version") != VERSION:
        return False
    t = ANALYSE.path(dossier).stat().st_mtime
    entrees = [f.path(dossier) for f in (COURSE, POSITIONS, CIRCUIT)]
    entrees.append(_reference(dossier, racine))
    return all(e is None or not e.exists() or e.stat().st_mtime <= t for e in entrees)


def analyser_dossier(dossier: Path, racine: Path | None = None, redecouper: bool = False,
                     ecrire: bool = True) -> dict:
    """Calcule l'analyse d'une course et l'écrit dans analyse.json.

    racine : dossier iRacingRetro/ (pour la référence des virages du circuit) ;
    par défaut deux niveaux au-dessus du dossier de la course.
    redecouper : refaire le découpage en virages et remplacer la référence."""
    dossier = Path(dossier)
    racine = Path(racine) if racine else racine_de(dossier)
    course = charger_donnees(dossier)
    virages, info = decoupage.decouper(course, racine, redecouper=redecouper)
    doc = analyser(course, virages, info)
    if ecrire:
        ANALYSE.write(dossier, doc)
        # ses virages situent l'attaque et la défense de la brique des événements, qui se recalcule
        from .. import events
        events.refresh(dossier)
    return doc


def charger(dossier: Path) -> dict | None:
    """Relit analyse.json (complété au format courant) ; None s'il est absent,
    illisible ou d'une version majeure inconnue."""
    return ANALYSE.read(dossier)
