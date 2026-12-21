"""Actions de la page « Analyses » : lancer l'analyse maintenant, l'arrêter, régler celle de chaque nuit,
supprimer toutes les analyses pour les refaire.

Le serveur local (`POST /api/analyses/...`) les appelle ; elles ne lancent jamais iRacing elles-mêmes :
elles démarrent `python -m iretro.lot` dans un processus à part (celui du lot du soir, avec son
verrou, son journal et son état), exactement comme la tâche programmée. Seul Windows pilote iRacing :
ailleurs, rien ne se lance (`can_run`).

Bibliothèque standard seulement ; `spawn`, `sim_open` et `apply_schedule` s'injectent pour les tests.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from . import analyses_view, course_data, lot, planification
from .formats import ANALYSE, CIRCUIT, COURSE, DRIVING, EVENTS, MOMENTS, POSITIONS


class ActionError(Exception):
    """Une action refusée, avec le code HTTP à répondre et un message clair."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def can_run() -> bool:
    """Seul le PC Windows pilote iRacing : l'analyse ne se lance que là."""
    return sys.platform == "win32"


def command(*, replay: str | None, shutdown: bool) -> list[str]:
    """Le lot à lancer : un seul replay (`replay`), ou tout ce qui attend."""
    return planification.lot_command((["--replay", replay] if replay else []) + (["--eteindre"] if shutdown else []))


def _spawn(cmd: list[str]) -> subprocess.Popen:
    """Démarre le lot dans son propre groupe de processus (il continue si l'appli se ferme) avec une
    console cachée, que tous ses sous-processus partagent : pas de fenêtre qui s'ouvre et se referme.
    (DETACHED_PROCESS n'a pas de console : chaque sous-processus en ouvrirait une, vu le 20/12.)"""
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    return subprocess.Popen(cmd, cwd=planification.code_dir(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags, close_fds=True)


START_TIMEOUT_S = 10.0   # le temps laissé au lot pour démarrer (Python, imports) et poser son verrou


def wait_started(root: Path, process, timeout_s: float) -> bool:
    """Attend que le lot lancé pose son verrou, pour que la page montre aussitôt la course « en cours ».
    Faux seulement si le lot s'est arrêté sans le poser ; s'il démarre lentement (PC chargé,
    antivirus), on répond quand même : la page le verra en cours à sa prochaine lecture."""
    end = time.monotonic() + timeout_s
    while True:
        if lot.lire_verrou(root / "lot" / "lot.verrou") is not None:
            return True
        if process is not None and process.poll() is not None:
            return lot.lire_verrou(root / "lot" / "lot.verrou") is not None
        if time.monotonic() >= end:
            return True
        time.sleep(0.2)


def run(root: Path, body: dict, *, replays: list[tuple[str, float]], spawn: Callable[[list[str]], object] = _spawn,
        runnable: bool | None = None, sim_open: Callable[[], bool] | None = None,
        start_timeout_s: float = START_TIMEOUT_S) -> dict:
    """Lance l'analyse de tout ce qui attend, ou d'une seule course (`body["id"]`), et ne répond
    qu'une fois le lot démarré : la vue redemandée juste après montre la course en cours."""
    if not (can_run() if runnable is None else runnable):
        raise ActionError(409, "L'analyse ne se lance que sur le PC Windows qui pilote iRacing.")
    view = analyses_view.build(root, replays=replays, can_run=True)
    if view["running"]:
        raise ActionError(409, "Une analyse est déjà en cours.")
    shutdown = bool(body.get("shutdown", False))
    replay = None
    if body.get("id"):
        replay = next((q["file"] for q in view["queue"] if q["id"] == body["id"]), None)
        if replay is None:
            raise ActionError(404, f"Cette course n'attend pas d'analyse : {body['id']}")
    elif not view["queue"]:
        raise ActionError(409, "Aucune course n'attend d'analyse.")
    # iRacing déjà ouvert (une course, ou une capture lancée hors de la page) : deux programmes se
    # battraient pour lui. On refuse plutôt que de laisser le lot attendre en silence.
    if (sim_open or lot.sim_ouvert)():
        raise ActionError(409, "iRacing est ouvert : ferme-le, puis relance l'analyse.")
    process = spawn(command(replay=replay, shutdown=shutdown))
    if not wait_started(root, process, start_timeout_s):
        raise ActionError(500, "L'analyse n'a pas démarré.")
    return {"started": True, "count": 1 if replay else len(view["queue"])}


def stop(root: Path) -> dict:
    """Demande l'arrêt de l'analyse en cours : le lot interrompt proprement l'étape en cours (iRacing
    refermé, son et écran remis), remet la course comme avant et s'arrête, sans éteindre le PC."""
    if lot.lire_verrou(root / "lot" / "lot.verrou") is None:
        raise ActionError(409, "Aucune analyse n'est en cours.")
    (root / "lot" / "arret.demande").write_text("", encoding="utf-8")
    return {"stopping": True}


def save_settings(root: Path, body: dict, *, apply_schedule: Callable[[dict], None] | None = None,
                  runnable: bool | None = None) -> dict:
    """Enregistre l'analyse de chaque nuit et la programme dans le Planificateur de tâches de Windows."""
    time_ = body.get("time")
    try:
        time_ = planification.verifier_heure(time_) if isinstance(time_, str) else None
    except ValueError as e:
        raise ActionError(422, str(e)) from e
    if time_ is None or not isinstance(body.get("nightly"), bool) or not isinstance(body.get("shutdown"), bool):
        raise ActionError(422, "Réglages attendus : nightly (oui/non), time (HH:MM), shutdown (oui/non).")
    settings = {"nightly": body["nightly"], "time": time_, "shutdown": body["shutdown"]}
    if can_run() if runnable is None else runnable:
        try:
            (apply_schedule or planification.appliquer)(settings)
        except planification.PlanificationError as e:
            raise ActionError(500, str(e)) from e
    return analyses_view.write_settings(root, settings)


# ---------------------------------------------------------------- supprimer toutes les analyses
# Ce que l'analyse calcule et sait refaire seule, à partir de ce qui est gardé (le replay archivé, sa
# trace, les vidéos) : les moments, les événements, les données de la course, l'analyse de
# performance et le pilotage par virage. Tout le reste est gardé, voir docs/api.md.
RESULT_FILES = tuple(f.filename for f in (MOMENTS, EVENTS, COURSE, POSITIONS, CIRCUIT, ANALYSE, DRIVING))
WEEKS_DIR = "semaines"   # bilans des semaines, refaits à partir des courses
VIDEOS_DIR = "videos"     # résumés montés (common.videos_dir), refaits à partir des vidéos filmées
RESET_ANSWER = "hamilton"   # « Qui a gagné le championnat du monde de F1 2021 ? » : clin d'œil voulu par Quentin


def answer_ok(answer: object) -> bool:
    """La réponse tapée pour confirmer, sans tenir compte de la casse ni des espaces (« Lewis Hamilton » aussi)."""
    if not isinstance(answer, str):
        return False
    text = "".join(answer.split()).lower()
    return text in (RESET_ANSWER, "lewis" + RESET_ANSWER)


def reset(root: Path, body: dict, *, replays: list[tuple[str, float]]) -> dict:
    """Supprime les résultats d'analyse des courses dont le replay est encore là et les remet à
    analyser : elles repartent dans « À analyser », pour la prochaine analyse (bouton ou nuit).
    Le résumé monté (`videos/<course>.mp4`) est supprimé aussi : refait à partir des vidéos filmées,
    sinon la reprise le croirait à jour et ne filmerait pas les nouveaux moments. Les vidéos filmées,
    les replays archivés, les traces, la télémétrie, le verdict d'iRacing, le découpage des circuits et
    les réglages sont gardés ; la prochaine analyse les réutilise au lieu de tout refilmer.
    Le verrou du lot est pris le temps de la suppression : aucune analyse ne démarre pendant ce temps."""
    if not answer_ok(body.get("answer")):
        raise ActionError(422, "Ce n'est pas la bonne réponse : rien n'a été supprimé.")
    (root / "lot").mkdir(parents=True, exist_ok=True)
    try:
        lock = lot.Verrou(root / "lot" / "lot.verrou").__enter__()
    except SystemExit:
        raise ActionError(409, "Une analyse est en cours : arrête-la ou attends la fin, puis recommence.") from None
    try:
        state_file = root / "lot" / "etat.json"
        state = lot.charger_etat(state_file)
        names = analyses_view.resettable(root, state, replays)
        if not names:
            raise ActionError(409, "Aucune course analysée à supprimer.")
        # L'état d'abord : si une suppression échoue ensuite, les courses sont déjà à refaire
        # (la prochaine analyse recalcule ce qui reste), jamais marquées faites sans leurs résultats.
        for name in names:
            state["replays"][name] = {"essais": 0, "etapes": {}}   # comme un replay jamais vu : repris quelle que soit sa date
        lot.sauver_etat(state_file, state)
        failed = []
        for name in names:
            stem = Path(name).stem
            targets = [root / "courses" / stem / f for f in RESULT_FILES] + [root / VIDEOS_DIR / f"{stem}.mp4"]
            for target in targets:
                try:
                    target.unlink(missing_ok=True)
                except OSError:
                    failed.append(target.name)
        shutil.rmtree(root / WEEKS_DIR, ignore_errors=True)
    finally:
        try:
            if (root / "courses").is_dir():
                course_data.update_index(root / "courses")   # sans les courses remises à analyser
        except Exception:  # noqa: BLE001 - l'index se refait à la prochaine extraction
            pass
        lock.__exit__(None, None, None)
    if failed:
        raise ActionError(500, f"{len(failed)} fichiers n'ont pas pu être supprimés (ouverts ailleurs ?) ; "
                               "les courses seront quand même refaites à la prochaine analyse.")
    return {"reset": len(names)}
