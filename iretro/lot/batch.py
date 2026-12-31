"""Le déroulé d'un lot : verrou, journal, courses l'une après l'autre, données périmées, tours des plus rapides, puis extinction."""
from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .. import batch_state
from ..config import config
from . import paths, pc, progress, race, recovery, steps, stop
from .journal import Double, log


@dataclass
class Lot:
    """Ce qu'un lot a à faire, et l'état qu'il tient à jour."""
    options: argparse.Namespace
    fichier_etat: Path
    etat: dict
    replays: dict[str, Path]                              # nom de course -> fichier du replay
    choisis: list[str]                                    # les courses à traiter, dans l'ordre
    avant: dict                                           # les entrées d'avant le lot
    morts: list[tuple[str, str | None, float | None]]     # laissées « en cours » par un lot mort
    sans_ecran: bool = False                              # le jeu n'a pas pu s'ouvrir où il faut : ce lot ne filme plus rien

    def sauver(self) -> None:
        batch_state.save_state(self.fichier_etat, self.etat)

    def remettre_comme_avant(self, nom: str) -> None:
        """La course reprendra à la prochaine analyse, sans compter d'essai ; ce qui était déjà fait
        (clips, vidéo vérifiée) est gardé. Jamais vue avant : une entrée vierge, pas rien, sinon une
        course ancienne, plus « nouvelle » depuis minuit, sortirait de la file « À analyser »."""
        self.etat["replays"][nom] = self.avant.get(nom) or {"essais": 0, "etapes": {}}


def derouler(lot: Lot) -> int:
    """Traite les courses choisies. Code de sortie : 0 fini, 2 reporté (simulateur ouvert), 3 arrêté."""
    debut = datetime.now()
    jdir = paths.dossier_lot() / "journal"
    jdir.mkdir(parents=True, exist_ok=True)
    with batch_state.Lock(paths.dossier_lot() / batch_state.LOCK_NAME, lot.choisis), \
            (jdir / f"{debut:%Y-%m-%d_%H%M}.log").open("a", encoding="utf-8") as journal:
        ecran = sys.stdout
        sys.stdout = Double(journal, ecran)
        stop.fichier_arret().unlink(missing_ok=True)   # reste d'un arrêt d'avant : il ne vise pas ce lot
        try:
            return _derouler(lot, debut)
        finally:
            stop.fichier_arret().unlink(missing_ok=True)
            sys.stdout = ecran


def _derouler(lot: Lot, debut: datetime) -> int:
    a = lot.options          # réglages [lot] de config.toml : relus à l'usage (config().lot), jamais figés
    log(f"Lot du soir : {len(lot.choisis)} replay(s) à traiter.")
    # Verrou pris : aucun autre lot ne vit, un replay « en cours » est celui d'un lot mort.
    recovery.reprendre_apres_lot_mort(lot.etat, lot.morts, sauver=lot.sauver)
    recovery.reprendre_lecture_morte()
    if sys.platform == "win32":
        recovery.reparer_filets()
    if lot.choisis and not pc.attendre_sim_ferme(config().lot.attente_sim_max_h * 3600):
        log("Analyse arrêtée à la demande." if stop.arret_demande() else
            "Le simulateur est resté ouvert : lot reporté, PC laissé allumé.")
        return 2
    from ..awake import keep_awake
    from ..common import lower_priority
    from ..fermeture import instantane
    lower_priority()
    keep_awake()                 # sans souris ni clavier, Windows mettrait le PC en veille au milieu d'une course
    a.avant_lot = instantane()   # ce qui était ouvert avant le lot n'est jamais fermé

    traitees: set[str] = set()
    arret = _traiter_les_courses(lot, traitees)
    if not arret:
        if not a.sans_rattrapage:
            steps.rattraper_extractions(lot.etat, traitees)
        steps.envoyer_a_distance()
        if _lire_les_plus_rapides(lot, traitees):
            steps.envoyer_a_distance()
        arret = stop.arret_demande()
    if arret:     # ni rattrapage, ni nouvelle date de lot, ni extinction : Quentin est là
        if a.eteindre:
            log("Analyse arrêtée : le PC reste allumé.")
        lot.sauver()
        return 3

    lot.etat["dernier_lot"] = _date_du_lot(lot, debut).isoformat(timespec="seconds")
    lot.sauver()
    faits = sum(1 for n in lot.choisis if lot.etat["replays"].get(n, {}).get("statut") == batch_state.DONE)
    log(f"Lot terminé en {duree_min(debut, datetime.now()):.0f} min : "
        f"{faits}/{len(lot.choisis)} replay(s) traités.")
    if a.eteindre and lot.choisis:
        pc.eteindre()
    elif a.eteindre:
        log("Aucun replay traité : le PC reste allumé.")
    return 0


def _traiter_les_courses(lot: Lot, traitees: set[str]) -> bool:
    """Les courses choisies, l'une après l'autre ; `traitees` reçoit celles qui ont été commencées.
    True si l'arrêt a été demandé."""
    for i, nom in enumerate(lot.choisis, 1):
        espace_min = config().lot.espace_min_go
        if paths.espace_libre_go() < espace_min:
            log(f"Moins de {espace_min} Go libres : lot arrêté, rien n'est supprimé.")
            # La date du lot va avancer : sans entrée à elles, ces courses ne seraient plus
            # « nouvelles » et ne seraient jamais reprises.
            progress.garder_en_attente(lot.etat, lot.choisis[i - 1:])
            return False
        if stop.arret_demande():
            return True
        log(f"=== {nom} ({i}/{len(lot.choisis)}) ===")
        traitees.add(nom)
        try:
            e = race.traiter(nom, lot.replays[nom], lot.etat, lot.options, sauver=lot.sauver)
        except stop.Arrete:
            lot.remettre_comme_avant(nom)
            lot.sauver()
            log(f"Analyse arrêtée à la demande : {nom} reprendra à la prochaine analyse.")
            return True
        except race.SansEcran as err: # panne du PC : aucun essai compté, et les suivantes rateraient aussi
            log(f"{err} : plus rien n'est filmé.")
            lot.sans_ecran = True
            lot.remettre_comme_avant(nom)
            progress.garder_en_attente(lot.etat, lot.choisis[i - 1:])
            lot.sauver()
            return False
        except Exception as err:  # noqa: BLE001  (une course ne doit jamais arrêter le lot)
            e = lot.etat["replays"].setdefault(nom, {})
            e["statut"] = batch_state.RETRY if e.get("essais", 0) < batch_state.max_tries() else batch_state.ABANDONED
            e["erreur"] = f"{type(err).__name__} : {err}"
            log(f"Erreur inattendue : {e['erreur']}")
        lot.sauver()
        log(f"{nom} : {e.get('statut')}" + (f" ({e['erreur']})" if e.get("erreur") else ""))
    return False


def _lire_les_plus_rapides(lot: Lot, traitees: set[str]) -> bool:
    """Le tour du plus rapide de chaque course que ce lot vient de faire. Après elles toutes : un quart d'heure chacun, et iRacing rouvert ;
    aucune course n'attend pour lui, ni n'est à refaire s'il se passe mal. Vrai s'il y en a un de plus."""
    if lot.sans_ecran or getattr(lot.options, "course_max_min", None):       # essai court
        return False
    lus = 0
    for nom in lot.choisis:
        e = lot.etat["replays"].get(nom, {})
        if stop.arret_demande() or nom not in traitees or e.get("statut") != batch_state.DONE:
            continue
        try:
            lus += race.lire_plus_rapide(nom, e, lot.options, lot.sauver) == progress.OK
        except race.SansEcran as err:       # les suivants rateraient aussi
            log(f"{err} : plus rien n'est filmé.")
            break
        except Exception as err:  # noqa: BLE001  (les courses sont faites : rien n'arrête plus le lot)
            log(f"Erreur inattendue : {type(err).__name__} : {err}")
    return lus > 0


def _date_du_lot(lot: Lot, debut: datetime) -> datetime:
    """La nouvelle date du lot, d'où partira le choix des prochaines courses « nouvelles »."""
    if not lot.options.replay:
        return debut
    # un seul replay : la date avance sans cacher ceux qui attendent encore
    attente = [r.stat().st_mtime for n, r in lot.replays.items()
               if n not in lot.etat["replays"] and r.stat().st_mtime >= batch_state.since(lot.etat, time.time())]
    return datetime.fromtimestamp(min([debut.timestamp(), *attente]))


def duree_min(debut: datetime, fin: datetime) -> float:
    """Durée d'un lot en minutes (`.seconds` oublierait les jours : un lot de 25 h en ferait 1)."""
    return (fin - debut).total_seconds() / 60
