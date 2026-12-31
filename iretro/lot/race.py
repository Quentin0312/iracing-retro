"""Une course traitée de bout en bout : archive, capture, compression, puis les données de l'appli. À part, le tour du plus rapide."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from .. import batch_state
from ..config import config
from . import archive, paths, process, progress, recovery, steps, stop
from .journal import log
from .process import CODE_FIGEE
from .progress import CODE_COURSE_RATEE, ECARTES, ECHEC, IGNOREE, OK

DELAI_PLUS_RAPIDE_S = 3600          # il se lit en un quart d'heure


class SansEcran(Exception):
    """Le jeu ne peut pas s'ouvrir où il faut (écran virtuel absent, casque VR, session verrouillée) : aucune course
    ne peut être filmée, et aucune n'y est pour rien. Le message dit pourquoi."""


def traiter(nom: str, source: Path, etat: dict, a, sauver=None) -> dict:
    """Traite la course `nom` et rend son entrée d'état. `a` : les options du lot (`main.lire_options`),
    avec `avant_lot`, ce qui était ouvert avant lui. Lève Arrete si l'arrêt est demandé."""
    e = etat["replays"].setdefault(nom, {"essais": 0, "etapes": {}})
    e["essais"] = e.get("essais", 0) + 1
    e["dernier_essai"] = datetime.now().isoformat(timespec="seconds")
    e["statut"] = batch_state.RUNNING
    et = e.setdefault("etapes", {})
    t0 = time.time()
    deja_min = e.get("duree_min") if e.get("essais", 0) > 1 and isinstance(e.get("duree_min"), (int, float)) else 0
    e["progress"] = {"current": None, "current_since": None, "finished": {}}
    d = paths.dossier_course(nom)

    def note(courante=None, finie=None):
        progress.noter_avancement(e, courante, finie, sauver)
        if stop.arret_demande():   # arrêt demandé : aucune étape de plus, et l'étape interrompue ne compte pas
            raise stop.Arrete()

    note("archive")
    _archiver(source, d, e)
    note(finie="archive")

    filmee_ici = False
    if _deja_filmee(d, et, essai=bool(getattr(a, "course_max_min", None))):
        log("Moments forts et course entière déjà faits.")
    else:
        note("capture")
        code = _capturer(nom, source, e, a)
        note(finie="capture")
        filmee_ici = et.get("course") == OK
        if code in ECARTES:
            return _ecarter(e, *ECARTES[code], deja_min + (time.time() - t0) / 60)

    if et.get("course") == OK and steps.a_compresser(d):
        note("compression")
        et["compression"] = steps.compresser(d, getattr(a, "garder_original", False))
    elif et.get("course") == OK:
        et["compression"] = OK
    else:
        et["compression"] = IGNOREE if et.get("course") == IGNOREE else ECHEC
    note(finie="compression")

    note("extraction")
    et["extraction"] = steps.extraire(nom) if et.get("retro") == OK else ECHEC
    note(finie="extraction")
    if et["extraction"] == OK:
        note("analyse")
        et["analyse"] = steps.analyser(nom)
        et["comparaison"] = steps.comparer(nom)      # moins d'une seconde, comptée dans l'analyse
        note("telemetrie", finie="analyse")
        et["telemetrie"] = steps.telemetrie(nom)
        if et["telemetrie"] == OK:
            et["tour"] = steps.dessiner_tour(nom)
        if filmee_ici and et["telemetrie"] == OK:
            steps.controler_son(d)
        # quelques secondes, comptées dans la dernière étape de la barre d'avancement de la page Analyses
        et["evenements"] = steps.evenements(nom)
        note(finie="telemetrie")
    note()

    e["statut"] = progress.statut_final(et)
    if e["statut"] == batch_state.DONE:
        e.pop("erreur", None)
    elif e["essais"] >= batch_state.max_tries():
        e["statut"] = batch_state.ABANDONED
    # durée totale de la course : les essais précédents comptent aussi, pas seulement la reprise
    e["duree_min"] = round(deja_min + (time.time() - t0) / 60, 1)
    return e


def _ecarter(e: dict, statut: str, raison: str, duree_min: float) -> dict:
    """Replay qui n'est pas une course à moi : ni échec ni nouvel essai. Vu en spectateur, sa trace reste, elle
    suffit à raconter la course d'un autre pilote (iretro.spectator)."""
    log(raison)
    e["statut"] = statut
    e["etapes"] = {k: e["etapes"][k] for k in ("archive", "retro", "course") if k in e["etapes"]}
    e.pop("erreur", None)
    e["progress"].update(current=None, current_since=None)
    e["duree_min"] = round(duree_min, 1)
    return e


def _archiver(source: Path, dossier: Path, e: dict) -> None:
    try:
        archive.archiver(source, paths.dossier_archives(), dossier)
        e["etapes"]["archive"] = OK
    except OSError as err:
        e["etapes"]["archive"] = ECHEC
        e["erreur"] = f"archivage : {err}"
        log(f"Archivage impossible : {err}")


def _deja_filmee(dossier: Path, et: dict, essai: bool) -> bool:
    """Moments forts et course entière faits par un essai précédent : rien à refaire dans le simulateur."""
    if et.get("course") == OK and not essai and not steps.course_filmee(dossier):
        # État « fait » mais vidéo absente, illisible ou coupée (simulateur perdu en cours de
        # capture, essai du 20/12) : la course est à refilmer, pas à compresser.
        et["course"] = ECHEC
    return et.get("retro") == OK and et.get("course") in (OK, IGNOREE) and (dossier / "moments.json").exists()


def lire_plus_rapide(nom: str, e: dict, a, sauver=None) -> str:
    """Le tour du plus rapide d'une course déjà faite, lu et filmé dans son replay. Elle le reste quoi qu'il arrive : raté, arrêté ou
    coupé net, il manque seulement. Rend le résultat de l'étape ; lève SansEcran si le jeu ne peut pas s'ouvrir où il faut."""
    etape, etapes = batch_state.FASTEST_STEP, e["etapes"]
    etapes[etape] = ECHEC                   # écrit avant de commencer : si le PC s'éteint, c'est la vérité
    progress.noter_avancement(e, etape, None, sauver)
    try:
        etapes[etape] = _lire_plus_rapide(nom, a)
    finally:
        progress.noter_avancement(e, None, etape, sauver)
        log(f"Tour du plus rapide de {nom} : {etapes[etape]}")
    return etapes[etape]


def _lire_plus_rapide(nom: str, a) -> str:
    """La lecture n'ouvre pas iRacing s'il sert déjà, et le referme elle-même ; arrêtée net, seul celui qu'elle avait ouvert se referme."""
    from ..common import IRACING_VIDEOS
    from ..fermeture import instantane
    if instantane() - a.avant_lot:          # le lot referme ce qu'il ouvre : Quentin s'apprête à courir, ou court
        log(f"iRacing a été ouvert entre-temps : le plus rapide de {nom} n'est pas filmé.")
        return ECHEC
    if paths.espace_libre_go() < config().lot.espace_min_go:
        log(f"Moins de {config().lot.espace_min_go} Go libres : le plus rapide de {nom} n'est pas filmé.")
        return ECHEC
    log(f"Tour du plus rapide de {nom}…")
    dossier = paths.dossier_course(nom)
    for essai in (1, 2):
        code = process.lancer(steps.commande_plus_rapide(dossier), DELAI_PLUS_RAPIDE_S, surveiller=[dossier, IRACING_VIDEOS])
        recovery.remettre_apres_lecture_tuee(a.avant_lot)
        if code != CODE_FIGEE or essai == 2:
            break
        log("Nouvel essai.")
    _verifier_ecran(code)
    return {0: OK, steps.CODE_PERSONNE: IGNOREE}.get(code, ECHEC)


def _verifier_ecran(code: int) -> None:
    """Lève SansEcran si le code de sortie de ce qui filmait dit que le jeu ne peut pas s'ouvrir où il faut."""
    from ..ecran_capture import CODE_SANS_ECRAN
    from ..iracing.display_mode import CODE_NOT_ON_MONITOR
    if code == CODE_SANS_ECRAN:
        raise SansEcran("L'écran virtuel n'apparaît pas")
    if code == CODE_NOT_ON_MONITOR:
        raise SansEcran("Le jeu ne s'ouvre pas à l'écran")      # la chaîne vient de dire pourquoi


def _capturer(nom: str, source: Path, e: dict, a) -> int:
    """La chaîne `iretro.retro`, retentée une fois si elle se fige. Renvoie son code de sortie. Lève SansEcran si le jeu ne peut pas s'ouvrir où il faut."""
    from ..common import IRACING_VIDEOS
    from ..fermeture import fermer_iracing
    cmd = steps.commande_retro(nom, not a.sans_course_entiere, a.camera_course, a.score_min,
                               getattr(a, "course_max_min", None), source.name)
    for essai_capture in (1, 2):
        debut_capture = time.time()
        code = process.lancer(cmd, a.duree_max_h * 3600, surveiller=[paths.dossier_course(nom), IRACING_VIDEOS])
        tuee = code in (-1, CODE_FIGEE)      # arrêtée net : rien de ce que la chaîne remet en finissant
        if tuee:
            recovery.lacher_son()            # simulateur rendu à la sortie par défaut avant sa fermeture
            recovery.remettre_mode_affichage()   # choix écran ou casque VR : l'appli est encore ouverte
        # filet de sécurité si la chaîne a planté sans refermer iRacing
        fermer_iracing(a.avant_lot, None, say=log)
        recovery.remettre_ecran()            # et sans remettre les réglages d'écran d'iRacing (écran virtuel)
        if tuee:
            recovery.remettre_apres_capture_tuee(nom, debut_capture)
        if code != CODE_FIGEE or essai_capture == 2:
            break
        log("Nouvel essai de la capture (la reprise garde ce qui est déjà fait).")
    _verifier_ecran(code)
    e["etapes"].update(progress.etapes_apres_retro(code, not a.sans_course_entiere))
    if code == CODE_FIGEE:
        e["erreur"] = "chaîne retro figée (aucun signe de vie), deux fois"
    elif code not in (0, CODE_COURSE_RATEE, *ECARTES):
        e["erreur"] = f"chaîne retro : code {code}"
    return code
