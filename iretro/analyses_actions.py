"""Actions de la page « Analyses » : lancer l'analyse maintenant, l'arrêter, régler celle de chaque nuit,
tout supprimer (remise à zéro des données de l'appli).

Le serveur local (`POST /api/analyses/...`) les appelle ; elles ne lancent jamais iRacing elles-mêmes :
elles démarrent `python -m iretro.lot` dans un processus à part (celui du lot du soir, avec son
verrou, son journal et son état), exactement comme la tâche programmée. Seul Windows pilote iRacing :
ailleurs, rien ne se lance (`can_run`).

Le lot ne se connaît que par son interface publique, `iretro.batch_state` (état, verrou, demande
d'arrêt) : jamais par `iretro.lot`. Bibliothèque standard seulement ; `spawn`, `sim_open` et
`apply_schedule` s'injectent pour les tests.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from . import analyses_view, batch_state, planification
from .formats import ANALYSIS_SETTINGS, IRACING_LAPS, PHOTO_DIR, TRACK_PHOTO, FormatError
from .remote.one_send import stop_running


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


def spawn(cmd: list[str]) -> subprocess.Popen:
    """Démarre le lot dans son propre groupe de processus (il continue si l'appli se ferme) avec une
    console cachée, que tous ses sous-processus partagent : pas de fenêtre qui s'ouvre et se referme.
    (DETACHED_PROCESS n'a pas de console : chaque sous-processus en ouvrirait une, vu le 20/12.)"""
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    return subprocess.Popen(cmd, cwd=planification.code_dir(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags, close_fds=True)


def iracing_open() -> bool:
    """iRacing est-il ouvert (une course, ou une capture lancée hors de la page) ?"""
    from .iracing.running import sim_running
    return sim_running()


START_TIMEOUT_S = 10.0   # le temps laissé au lot pour démarrer (Python, imports) et poser son verrou


def wait_started(root: Path, process, timeout_s: float) -> bool:
    """Attend que le lot lancé pose son verrou, pour que la page montre aussitôt la course « en cours ».
    Faux seulement si le lot s'est arrêté sans le poser ; s'il démarre lentement (PC chargé,
    antivirus), on répond quand même : la page le verra en cours à sa prochaine lecture."""
    end = time.monotonic() + timeout_s
    while True:
        if batch_state.read_lock(root / "lot") is not None:
            return True
        if process is not None and process.poll() is not None:
            return batch_state.read_lock(root / "lot") is not None
        if time.monotonic() >= end:
            return True
        time.sleep(0.2)


def run(root: Path, body: dict, *, replays: list[tuple[str, float]], spawn: Callable[[list[str]], object] = spawn,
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
        replay = next((q["file"] for q in view["queue"] if q["id"] == body["id"]), None) or abandoned(root, body["id"], replays)
        if replay is None:
            raise ActionError(404, f"Cette course n'attend pas d'analyse : {body['id']}")
    elif not view["queue"]:
        raise ActionError(409, "Aucune course n'attend d'analyse.")
    # iRacing déjà ouvert (une course, ou une capture lancée hors de la page) : deux programmes se
    # battraient pour lui. On refuse plutôt que de laisser le lot attendre en silence.
    if (sim_open or iracing_open)():
        raise ActionError(409, "iRacing est ouvert : ferme-le, puis relance l'analyse.")
    process = spawn(command(replay=replay, shutdown=shutdown))
    if not wait_started(root, process, start_timeout_s):
        raise ActionError(500, "L'analyse n'a pas démarré.")
    return {"started": True, "count": 1 if replay else len(view["queue"])}


def abandoned(root: Path, race_id: str, replays: list[tuple[str, float]]) -> str | None:
    """Le replay d'une course abandonnée après plusieurs essais, si iRacing l'a encore : « Réessayer »
    dans l'historique. Le lot lui rend alors tous ses essais."""
    entries = batch_state.load_state(root / "lot")["replays"]
    return next((name for name, _ in replays if Path(name).stem == race_id
                 and entries.get(name, {}).get("statut") == batch_state.ABANDONED), None)


def stop(root: Path) -> dict:
    """Demande l'arrêt de l'analyse en cours : le lot interrompt proprement l'étape en cours (iRacing
    refermé, son et écran remis), remet la course comme avant et s'arrête, sans éteindre le PC."""
    if batch_state.read_lock(root / "lot") is None:
        raise ActionError(409, "Aucune analyse n'est en cours.")
    batch_state.stop_file(root / "lot").write_text("", encoding="utf-8")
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


# ---------------------------------------------------------------- tout supprimer
# Remise à zéro des données de l'appli : tout ce que l'outil a produit dans iRacingRetro/ disparaît
# (courses, vidéos, analyses, semaines, découpage des circuits, historique des analyses, journaux).
# Les courses déjà analysées reviennent dans « À analyser ».
# Restent les copies des replays (`replays/`), ce que l'appli ne sait pas refaire seule (KEPT : le verdict d'iRacing de chaque
# course, la photo de chaque circuit) et ce qui fait fonctionner l'appli, pas ses données : les réglages de l'analyse de chaque nuit,
# et `etat/` (réglages d'origine d'iRacing et du son, sauvegardés pour être remis). On ne supprime que
# des dossiers connus de l'outil, jamais tout le dossier racine : un réglage de dossier erroné ne peut
# pas effacer autre chose.
DATA_DIRS = ("courses", "videos", "semaines", "circuits", "diagnostics", "logs", "traces", "demo", "spectateur",
             "distance", "partage")
KEPT = {"courses": (IRACING_LAPS.filename,), "circuits": (TRACK_PHOTO.filename, PHOTO_DIR)}    # gardé dans chaque dossier où est le premier
RESET_ANSWER = "hamilton"   # « Qui a gagné le championnat du monde de F1 2021 ? » : la blague voulue par Quentin


def answer_ok(answer: object) -> bool:
    """La réponse tapée pour confirmer, sans tenir compte de la casse ni des espaces (« Lewis Hamilton » aussi)."""
    if not isinstance(answer, str):
        return False
    text = "".join(answer.split()).lower()
    return text in (RESET_ANSWER, "lewis" + RESET_ANSWER)


def reset(root: Path, body: dict) -> dict:
    """Supprime toutes les données de l'appli (voir DATA_DIRS). Les copies des replays sont gardées
    (choix de Quentin du 21/12 : une copie ne se recrée pas si iRacing a effacé l'original), et ce que dit KEPT
    aussi, à sa place : la nouvelle analyse de la course le retrouve. Refusé pendant une analyse ; le verrou du lot est pris le temps de la
    suppression, pour qu'aucune ne démarre entre-temps."""
    if not answer_ok(body.get("answer")):
        raise ActionError(422, "Ce n'est pas la bonne réponse : rien n'a été supprimé.")
    lot_dir = root / "lot"
    lot_dir.mkdir(parents=True, exist_ok=True)
    try:
        lock = batch_state.Lock(lot_dir).__enter__()
    except SystemExit:
        raise ActionError(409, "Une analyse est en cours : arrête-la ou attends la fin, puis recommence.") from None
    if not stop_running():                 # il lit les vidéos ; le verrou du lot empêche le suivant de partir
        lock.__exit__(None, None, None)
        raise ActionError(409, "Un envoi vers la page web est en cours : recommence dans un instant.")
    failed: list[str] = []

    def remove(path: Path) -> None:
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        except OSError:
            failed.append(path.name)

    def clear(parent: Path, kept: tuple[str, ...]) -> None:
        """Vide chaque dossier de `parent`, sauf ce qu'on y garde."""
        if not parent.is_dir() or parent.is_symlink():
            remove(parent)
            return
        for folder in parent.iterdir():
            if folder.is_symlink() or not (folder / kept[0]).is_file():
                remove(folder)
                continue
            for path in folder.iterdir():
                if path.name not in kept:
                    remove(path)
        if not any(parent.iterdir()):
            remove(parent)

    try:
        # Les courses déjà passées par l'analyse repartent dans « À analyser » (celles dont iRacing a
        # encore le replay) : une entrée neuve chacune, comme un replay jamais vu, sans historique.
        try:
            known = list(batch_state.load_state(lot_dir)["replays"])
        except (OSError, FormatError) as e:
            raise ActionError(500, f"État des analyses illisible, rien n'a été supprimé : {e}") from e
        for name in DATA_DIRS:
            if name in KEPT:
                clear(root / name, KEPT[name])
            elif (root / name).exists():
                remove(root / name)
        kept = {ANALYSIS_SETTINGS.filename, batch_state.LOCK_NAME}
        for path in lot_dir.iterdir():
            if path.name not in kept:
                remove(path)
        batch_state.save_state(lot_dir, batch_state.reset_entries(known))
        analyses_view.restart_schedule(root)
    finally:
        lock.__exit__(None, None, None)
    if failed:
        raise ActionError(500, f"Pas tout supprimé : {len(failed)} fichiers sont ouverts ailleurs. Ferme-les et recommence.")
    return {"reset": True}
