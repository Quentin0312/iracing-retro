"""Bilan d'une semaine de course : brique indépendante, sans interface.

Agrège les courses d'une même semaine iRacing (même circuit, même voiture) à
partir de leurs `course.json` (extraction) et `analyse.json` (analyse de
performance, `iretro.perf`) et écrit `semaine.json` : carte des virages
colorés, tous mes passages dans chaque virage avec où les revoir, moi face aux
autres virage par virage, évolution course après course, zones de
dépassement, faits de la semaine (dont l'action de la semaine) et moments du
montage de la semaine. Format : docs/format-semaine.md.

Ne dépend ni d'iRacing ni des positions brutes, seulement de la bibliothèque
standard : tourne sous Windows et Linux.

    from iretro import semaine
    semaine.lister(racine)                     # {clé: [courses]}
    doc = semaine.calculer(racine, cle)        # calcule et écrit semaines/<clé>/semaine.json
    doc = semaine.charger(racine, cle)         # relit

En ligne de commande : python -m iretro.semaine --help
"""
from __future__ import annotations

from pathlib import Path

from ..formats import SEMAINE
from .calculs import FORMAT, VERSION, bilan
from .donnees import cle_semaine, lire_course, lire_semaine, lister_semaines, reference_virages

FICHIER = SEMAINE.filename

__all__ = ["FORMAT", "VERSION", "FICHIER", "lister", "cle_de", "chemin", "calculer", "charger", "a_jour"]


def lister(racine: Path) -> dict[str, list[str]]:
    """Toutes les semaines : {clé: [noms des courses, de la plus ancienne à la plus récente]}."""
    return lister_semaines(racine)


def cle_de(dossier_course: Path) -> str | None:
    """Clé de la semaine d'une course (iRacingRetro/courses/<course>/)."""
    c = lire_course(dossier_course)
    return cle_semaine(c.manifeste) if c else None


def chemin(racine: Path, cle: str) -> Path:
    return Path(racine) / "semaines" / cle / FICHIER


def _entrees(racine: Path, cle: str) -> tuple[list, dict | None, Path | None]:
    courses = lire_semaine(racine, cle)
    if not courses:
        return [], None, None
    circuit_id = (courses[-1].manifeste.get("circuit") or {}).get("id")
    ref, chemin_ref = reference_virages(racine, circuit_id)
    return courses, ref, chemin_ref


def calculer(racine: Path, cle: str, ecrire: bool = True, analyser: bool = False) -> dict:
    """Calcule le bilan de la semaine `cle` et l'écrit dans semaines/<clé>/semaine.json.

    analyser : lance d'abord l'analyse de performance (iretro.perf) des courses
    dont analyse.json manque ou n'est plus à jour. Sans cela, la brique ne fait
    que lire : une course sans analyse n'entre que dans l'évolution et les faits."""
    racine = Path(racine)
    if analyser:
        from .. import perf
        for nom in lister_semaines(racine).get(cle) or []:
            d = racine / "courses" / nom
            if not perf.a_jour(d, racine):
                perf.analyser_dossier(d, racine)
    courses, ref, chemin_ref = _entrees(racine, cle)
    rel = chemin_ref.relative_to(racine).as_posix() if chemin_ref else None
    doc = bilan(cle, courses, ref, rel)
    if ecrire:
        SEMAINE.write(chemin(racine, cle), doc)
    return doc


def charger(racine: Path, cle: str) -> dict | None:
    """Relit semaine.json ; None s'il est absent, illisible ou d'une version majeure inconnue."""
    return SEMAINE.read(chemin(racine, cle))


def a_jour(racine: Path, cle: str) -> bool:
    """semaine.json existe, couvre les mêmes courses et est plus récent que tout ce dont il est tiré."""
    out = chemin(racine, cle)
    doc = charger(racine, cle)
    if doc is None or doc.get("version") != SEMAINE.version:   # écrit par un outil plus ancien : à recalculer
        return False
    courses, ref, chemin_ref = _entrees(racine, cle)
    if [c["id"] for c in doc["calcul"]["courses"]] != [c.id for c in courses]:
        return False
    t = out.stat().st_mtime
    entrees = [f for c in courses for f in c.fichiers] + ([chemin_ref] if ref else [])
    return all(not f.exists() or f.stat().st_mtime <= t for f in entrees)
