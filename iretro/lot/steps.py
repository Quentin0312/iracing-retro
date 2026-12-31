"""Les étapes d'une course, chacune lancée dans son processus : commande, « déjà à jour ? », résultat.

La capture (`commande_retro`) est conduite par `race`, qui la surveille et la retente.
"""
from __future__ import annotations

import copy
import sys
from collections.abc import Callable, Collection
from pathlib import Path

from ..config import config
from ..formats import FULL_RACE, MOMENTS, is_filmed, needs_compression
from . import paths, process, stop
from .journal import log
from .progress import ECHEC, IGNOREE, OK

MODULE_EXTRACTION = "iretro.course_data"
MODULE_ANALYSE = "iretro.perf"
MODULE_COMPARAISON = "iretro.reference"
MODULE_TELEMETRIE = "iretro.telemetrie"
MODULE_TOUR = "iretro.driven_lap"
MODULE_EVENEMENTS = "iretro.events"
MODULE_PLUS_RAPIDE = "iretro.seen_laps"
MODULE_DISTANCE = "iretro.remote.sync"
MODULE_CONTROLE_SON = "iretro.controle_son"
CODE_SANS_TELEMETRIE = 2            # code de iretro.telemetrie et iretro.driven_lap : la course n'a pas de quoi
CODE_PERSONNE = 2                   # code de iretro.seen_laps : aucun plus rapide à lire, ou pas de quoi le lire


def commande_retro(nom: str, course_entiere: bool, camera: str, score_min: int | None,
                   course_max_min: float | None = None, fichier: str | None = None) -> list[str]:
    """`nom` : le nom de la course ; `fichier` : celui du replay, s'il diffère (nom réutilisé par iRacing)."""
    # Vidéo montée des moments : à la demande, plus la nuit (décision de Quentin du 20/12)
    cmd = [sys.executable, "-m", "iretro.retro", nom, "--reprendre", "--sans-montage"]
    if fichier and fichier != nom:
        cmd[3:4] = [fichier, "--course", Path(nom).stem]
    if not course_entiere:
        cmd += ["--sans-capture"]
    else:
        cmd += ["--camera-course", camera]
        if course_max_min:
            cmd += ["--course-max-min", str(course_max_min)]
    if score_min is not None:
        cmd += ["--score-min", str(score_min)]
    return cmd


def commande_plus_rapide(dossier: Path) -> list[str]:
    return [sys.executable, "-m", MODULE_PLUS_RAPIDE, str(dossier), "--lot"]


def course_filmee(dossier: Path) -> bool:
    """La course entière est bien filmée : manifeste complet, vidéos présentes."""
    return is_filmed(dossier)


def analyse_a_garder(dossier: Path) -> bool:
    """La course a des moments forts que rien ne refera : un essai court les remplacerait par les siens.
    Capture coupée ou essai précédent (manifeste incomplet) : la vraie analyse les refera de toute façon."""
    return MOMENTS.path(dossier).exists() and (FULL_RACE.read(dossier) or {}).get("complete") is not False


def a_compresser(dossier: Path) -> bool:
    """La course entière existe et un de ses segments n'est pas encore compressé."""
    return needs_compression(dossier)


def compresser(dossier: Path, garder_original: bool = False) -> str:
    log("Compression de la course entière…")
    cmd = [sys.executable, "-m", "iretro.compression", str(dossier)] + (["--garder-original"] if garder_original else [])
    return OK if process.lancer(cmd, 3 * 3600, surveiller=[dossier]) == 0 else ECHEC   # la vidéo compressée grossit


# ---------- données de l'appli, sans le simulateur ----------
def _refaire(dossier: Path, source: str, a_jour: Callable[[Path], bool], annonce: str, module: str, delai_s: float) -> str:
    """Lance `python -m module dossier`, sauf si `source` manque (échec) ou si le résultat est à jour."""
    if not (dossier / source).exists():
        return ECHEC
    if a_jour(dossier):
        return OK
    log(annonce)
    code = process.lancer([sys.executable, "-m", module, str(dossier)], delai_s)
    if module in (MODULE_TELEMETRIE, MODULE_TOUR) and code == CODE_SANS_TELEMETRIE:
        return IGNOREE
    return OK if code == 0 else ECHEC


def extraction_a_jour(dossier: Path) -> bool:
    """course.json plus récent que tout ce dont il est tiré (règle du module d'extraction)."""
    from ..course_data import is_up_to_date
    return bool(is_up_to_date(dossier))


def extraire(nom: str) -> str:
    return _refaire(paths.dossier_course(nom), "trace.jsonl.gz", extraction_a_jour,
                    f"Extraction des données de {nom}…", MODULE_EXTRACTION, 1800)


def analyse_a_jour(dossier: Path) -> bool:
    from ..perf import a_jour
    return a_jour(dossier)


def analyser(nom: str) -> str:
    """Analyse de performance, une fois les données extraites."""
    return _refaire(paths.dossier_course(nom), "course.json", analyse_a_jour,
                    f"Analyse de performance de {nom}…", MODULE_ANALYSE, 900)


def comparaison_a_jour(dossier: Path) -> bool:
    from ..reference import is_up_to_date
    return is_up_to_date(dossier)


def comparer(nom: str) -> str:
    """Moi face à un pilote plus rapide (reference_gap.json), une fois l'analyse faite."""
    return _refaire(paths.dossier_course(nom), "analyse.json", comparaison_a_jour,
                    f"Comparaison de {nom}…", MODULE_COMPARAISON, 900)


def telemetrie_a_jour(dossier: Path) -> bool:
    from ..telemetrie import a_jour
    return a_jour(dossier)


def telemetrie(nom: str) -> str:
    """Télémétrie de ma voiture découpée par virage, une fois les données extraites."""
    return _refaire(paths.dossier_course(nom), "course.json", telemetrie_a_jour,
                    f"Télémétrie de {nom}…", MODULE_TELEMETRIE, 900)


def tour_a_jour(dossier: Path) -> bool:
    from ..driven_lap import is_up_to_date
    return is_up_to_date(dossier)


def dessiner_tour(nom: str) -> str:
    """Mon meilleur tour sur la carte (driven_lap.json), une fois la télémétrie découpée ; sans objet sans elle."""
    return _refaire(paths.dossier_course(nom), "pilotage.json", tour_a_jour,
                    f"Meilleur tour de {nom}…", MODULE_TOUR, 900)


def controler_son(dossier: Path) -> None:
    """Course qu'on vient de filmer : le son est-il calé sur l'image ? Dit au journal, sans rien décider."""
    process.lancer([sys.executable, "-m", MODULE_CONTROLE_SON, str(dossier)], 300)


def evenements_a_jour(dossier: Path) -> bool:
    from ..events import is_up_to_date
    return is_up_to_date(dossier)


def evenements(nom: str) -> str:
    """Événements de ma course (events.json), une fois l'extraction, l'analyse et la télémétrie faites."""
    return _refaire(paths.dossier_course(nom), "course.json", evenements_a_jour,
                    f"Événements de {nom}…", MODULE_EVENEMENTS, 900)


def rattraper_extractions(etat: dict, deja_vues: Collection[str] = ()) -> None:
    """Courses terminées dont les données ne sont plus à jour (extraction, analyse, comparaison, télémétrie, tour, événements).
    `deja_vues` : celles que ce lot vient de traiter, déjà à jour (sinon « Pas de télémétrie » deux fois), sauf si un
    autre replay de la même course vient de lui donner un relevé plus long (`iretro.same_race`)."""
    for nom, e in etat["replays"].items():
        if nom in deja_vues and (e.get("etapes", {}).get("extraction") != OK or extraction_a_jour(paths.dossier_course(nom))):
            continue
        if stop.arret_demande():
            return
        avant = copy.deepcopy(e)
        rattraper_une(nom, e)
        if stop.arret_demande():      # étape interrompue : ni échec noté, ni rien de changé
            etat["replays"][nom] = avant
            return


def rattraper_une(nom: str, e: dict) -> None:
    """Les données d'une course terminée remises à jour (extraction, analyse, comparaison, télémétrie, tour, événements)."""
    etapes, d = e.get("etapes", {}), paths.dossier_course(nom)
    if etapes.get("retro") == OK and not extraction_a_jour(d):
        etapes["extraction"] = extraire(nom)
    if etapes.get("extraction") != OK:
        return
    if not analyse_a_jour(d):
        etapes["analyse"] = analyser(nom)
    if not comparaison_a_jour(d):
        etapes["comparaison"] = comparer(nom)
    # « ignoree » (pas de .ibt) est retenté aussi : le dossier des .ibt a pu être corrigé ou
    # complété depuis ; c'est rapide, le rattachement ne lit d'abord que les en-têtes
    if not telemetrie_a_jour(d):
        etapes["telemetrie"] = telemetrie(nom)
    if etapes.get("telemetrie") == OK and not tour_a_jour(d):
        etapes["tour"] = dessiner_tour(nom)
    # en dernier : ils lisent l'analyse et la télémétrie ; seul un events.json périmé est refait
    if not evenements_a_jour(d):
        etapes["evenements"] = evenements(nom)


def envoyer_a_distance() -> None:
    """La page web privée mise à jour avec ce que la nuit a produit, si elle est réglée. Un envoi raté ne change
    rien au lot : il repartira à la prochaine ouverture de l'appli."""
    if stop.arret_demande() or not (config().distance.adresse and config().distance.jeton):
        return
    log("Envoi à la page web…")
    process.lancer([sys.executable, "-m", MODULE_DISTANCE, "--lot"], 3 * 3600)
