"""Remise en ordre après une capture tuée en route ou un lot mort (processus tué, PC coupé)."""
from __future__ import annotations

import importlib
from pathlib import Path

from .. import batch_state
from ..config import config
from . import paths, progress, steps
from .journal import log


def lots_morts(etat: dict) -> list[tuple[str, str | None, float | None]]:
    """Replays laissés « en cours » par un lot dont le processus a disparu (tué avec la session qui
    l'avait lancé, PC coupé) : (nom, étape en cours, début de l'étape). À lire avant toute
    modification de l'état, et à traiter seulement une fois le verrou pris (aucun lot vivant)."""
    return [(n, (e.get("progress") or {}).get("current"), progress.debut_etape(e))
            for n, e in etat["replays"].items() if e.get("statut") == batch_state.RUNNING]


def jeter_capture_partielle(nom: str, depuis: float | None, raison: str) -> None:
    """Ce que la capture tuée a laissé, créé entre `depuis` et la fin au plus tard de son étape
    (temps limite d'une course) : la vidéo qu'iRacing a commencé à écrire (elle n'a pu ni l'arrêter
    ni la ranger), une vidéo de la course entière déjà rangée mais sans manifeste, le son partiel.
    Supprimés comme pour l'arrêt à la demande : la reprise refilme. Rien de ce qui est daté
    avant ou après (vidéo filmée plus tard par Quentin) n'est touché."""
    from ..common import IRACING_VIDEOS
    from ..formats import FULL_RACE
    from ..iracing.videos import created, discard_interrupted_capture, new_files, snapshot, snapshot_at
    d = paths.dossier_course(nom)
    if depuis is None or steps.course_filmee(d):
        return
    jusqu_a = depuis + config().lot.duree_max_course_h * 3600 * 2 + 3600   # deux essais, et la marge
    avant = snapshot_at(IRACING_VIDEOS, depuis, jusqu_a)
    try:
        listees = {Path(sg.get("fichier", "")).name for sg in (FULL_RACE.read(d) or {}).get("segments", [])}
    except Exception:  # noqa: BLE001  (manifeste illisible : rien n'y est listé)
        listees = set()
    partiels = [f for f in [d / "course_entiere.wav"] if f.exists()]
    for f in snapshot(d):                     # rangée dans le dossier de la course, jamais datée
        try:
            if f.name.startswith("course_entiere") and f.name not in listees and depuis <= created(f) <= jusqu_a:
                partiels.append(f)
        except OSError:
            pass
    if new_files(IRACING_VIDEOS, avant) or partiels:
        discard_interrupted_capture(IRACING_VIDEOS, avant, partiels, say=log, reason=raison)


def lacher_son() -> None:
    """Simulateur encore ouvert, juste avant de le fermer : rendu à la sortie audio par défaut."""
    try:
        from ..son_capture import lacher
        lacher(say=log)
    except Exception as err:  # noqa: BLE001
        log(f"Son d'iRacing non rendu avant fermeture : {err} (le gardien le remettra).")


def remettre_mode_affichage() -> None:
    """Appli iRacing encore ouverte, juste avant de la fermer : le choix écran ou casque VR y est remis (sinon le
    gardien le remet à sa prochaine ouverture). Ne lève jamais."""
    from ..iracing.display_mode import try_restore
    try_restore(say=log)


def remettre_ecran() -> None:
    """Réglages d'écran d'iRacing remis et écran virtuel retiré, si la chaîne n'a pas pu le faire."""
    try:
        from ..ecran_capture import restaurer
        restaurer(say=log)
    except Exception as err:  # noqa: BLE001
        log(f"Réglages d'écran d'iRacing non restaurés : {err}")


def remettre_son_et_appli() -> None:
    """Ce que la chaîne remet en se terminant et que le lot ne remet pas déjà : sortie audio
    d'iRacing (sinon le gardien la remet à son prochain lancement) et place de l'appli iRacing."""
    try:
        from ..son_capture import restaurer as restaurer_son
        restaurer_son(say=log)
    except Exception as err:  # noqa: BLE001
        log(f"Son d'iRacing non remis : {err} (le gardien le remettra).")
    try:
        from ..fenetres_ui import remettre_appli_plus_tard
        remettre_appli_plus_tard(say=log)
    except Exception as err:  # noqa: BLE001
        log(f"Place de l'appli iRacing non remise : {err}")
    reparer_filets()


def reparer_filets() -> None:
    """Entrées RunOnce (son, appli iRacing, écran virtuel, choix écran ou casque VR) d'une chaîne tuée net : reposées ou retirées si leur
    script a disparu, pour que Windows ne lance rien d'absent à l'ouverture de session."""
    for module in ("son_capture", "fenetres_ui", "ecran_capture", "iracing.display_mode"):
        try:
            importlib.import_module(f".{module}", "iretro").reparer_filet(say=log)
        except Exception as err:  # noqa: BLE001
            log(f"Remise à l'ouverture de session non vérifiée ({module}) : {err}")


def remettre_apres_capture_tuee(nom: str, depuis: float) -> None:
    """Après une capture arrêtée net par le lot (figée ou temps dépassé), iRacing déjà refermé."""
    remettre_son_et_appli()
    jeter_capture_partielle(nom, depuis, "Capture arrêtée net")


def replay_hors_ligne(ir) -> bool:
    """Le simulateur lit un replay enregistré (ouvert hors ligne, comme le fait la chaîne), pas une
    session en direct, même regardée en replay."""
    try:
        mode = str(((ir["WeekendInfo"] or {}).get("SimMode")) or "").lower()
        return bool(ir["IsReplayPlaying"]) and mode == "replay" and not ir["IsOnTrack"]
    except Exception:  # noqa: BLE001  (connexion perdue : on ne sait pas)
        return False


def fermer_sim_orphelin() -> None:
    """iRacing resté ouvert par un lot mort. Le simulateur est refermé seulement si c'est encore le sien
    (`ecran_capture.reglages_a_remettre` : refermé depuis, tout a été remis, et celui-ci est à Quentin) et
    s'il lit un replay hors ligne (jamais une session en direct). L'appli iRacing l'est seulement si la chaîne l'a
    ouverte et déplacée (`fenetres_ui.appli_deplacee`) : sinon, elle a pu l'être par Quentin.
    Sans réponse du SDK, on ne sait pas : tout reste ouvert (le lot attend alors que le simulateur
    soit fermé, comme pour une course)."""
    from ..ecran_capture import reglages_a_remettre
    from ..fenetres_ui import appli_deplacee
    from ..fermeture import SIM_EXE, UI_EXE, fermer_iracing, mettre_en_pause, processus, sim_ouvert
    garder = set() if appli_deplacee() else {UI_EXE}
    if sim_ouvert():
        if not reglages_a_remettre():
            log("iRacing a été rouvert depuis : laissé ouvert.")
            return
        from ..common import connect
        ir = connect(timeout_s=10)
        if ir is None or not replay_hors_ligne(ir):
            log("iRacing est ouvert sans lire de replay hors ligne : laissé ouvert.")
            return
        mettre_en_pause(ir)
        lacher_son()
        fermer_iracing(garder, ir, say=log)
    elif not garder and UI_EXE.lower() in processus():
        fermer_iracing({SIM_EXE}, None, say=log)        # l'appli seule, ouverte par le lot mort


def remettre_iracing() -> None:
    """Un processus mort avait ouvert iRacing : simulateur refermé, choix d'affichage, réglages, son et appli remis."""
    from ..fermeture import sim_ouvert
    if not sim_ouvert():             # ouvert, Quentin est peut-être en course : le gardien le fera après
        remettre_mode_affichage()
    fermer_sim_orphelin()
    remettre_ecran()
    remettre_son_et_appli()


def reprendre_lecture_morte() -> None:
    """Une lecture du tour d'un autre pilote (iretro.seen_laps) tuée net. En plein film, iRacing enregistre encore sur l'écran virtuel, et
    le lot attendrait qu'il se ferme. À faire une fois le verrou pris : aucune lecture ne vit."""
    from ..seen_laps import cut_short
    if not cut_short():
        return
    from ..fermeture import sim_ouvert
    log("Une lecture du tour d'un autre pilote s'est arrêtée net (processus disparu) : remise en ordre.")
    remettre_iracing()
    if sim_ouvert():                 # laissé ouvert, il sert à autre chose : ses films s'effaceront la prochaine fois
        return
    try:
        from ..seen_laps import filming
        filming.clean_up(log)
    except Exception as err:  # noqa: BLE001  (fichier occupé : l'analyse n'attend pas après des films)
        log(f"Films de cette lecture non effacés : {err} (nouvel essai à la prochaine analyse).")


def remettre_apres_lecture_tuee(avant) -> None:
    """Après une lecture lancée par le lot, si elle a été arrêtée net (figée, temps dépassé). Son iRacing est refermé même s'il ne répond
    plus : tant que ses réglages restent à remettre, c'est encore lui. `avant` : ce qui était ouvert avant le lot."""
    from ..ecran_capture import reglages_a_remettre
    from ..fermeture import fermer_iracing, sim_ouvert
    from ..seen_laps import cut_short
    if cut_short() and sim_ouvert() and reglages_a_remettre():
        lacher_son()
        remettre_mode_affichage()
        fermer_iracing(avant, None, say=log)
    reprendre_lecture_morte()


def reprendre_apres_lot_mort(etat: dict, morts: list[tuple[str, str | None, float | None]], sauver=None) -> None:
    """Remise en ordre de ce qu'un lot mort a laissé : simulateur ouvert sur un replay, réglages
    d'écran et son d'iRacing changés, vidéo et son partiels de la capture, replay resté « en cours »
    (il compte comme un essai raté et sera repris, sauf s'il ne lui manquait que le tour du plus rapide)."""
    if not morts:
        return
    for nom, etape, _ in morts:
        log(f"Le lot précédent s'est arrêté net pendant « {etape or 'une étape'} » de {nom} "
            "(processus disparu, rien de remis) : remise en ordre.")
    if any(etape == "capture" for _, etape, _ in morts):
        remettre_iracing()
    for nom, etape, debut in morts:
        if etape == "capture":
            jeter_capture_partielle(nom, debut, "Capture d'un lot arrêté net")
        e = etat["replays"].get(nom)
        if e is None:
            continue
        if etape == "plus_rapide":           # la course était faite avant elle
            e["statut"] = batch_state.DONE
            e["etapes"]["plus_rapide"] = progress.ECHEC
            e.pop("erreur", None)
        else:
            e["statut"] = batch_state.RETRY if e.get("essais", 0) < batch_state.max_tries() else batch_state.ABANDONED
            e["erreur"] = f"lot arrêté net pendant « {etape or 'une étape'} »"
        progress.noter_avancement(e)
    if sauver:
        sauver()
