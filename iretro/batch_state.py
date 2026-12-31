"""Interface publique du lot de nuit : son état, son verrou, la demande d'arrêt et la règle qui
choisit les courses à analyser.

Seul module du lot que le serveur local et la page Analyses connaissent : ils n'importent jamais
`iretro.lot` (qui pilote iRacing et lance les étapes). Le lot s'en sert aussi, pour que les deux
côtés lisent et écrivent les mêmes fichiers de la même façon (docs/format-lot-etat.md) :

  lot/etat.json        état de chaque replay, format `iretro.batch-state` (iretro.formats.BATCH_STATE)
  lot/lot.verrou       le lot qui tourne : {"pid", "started", "replays"}
  lot/arret.demande    posé par le bouton Arrêter, effacé par le lot

Les réglages (`[lot]` de config.toml) sont relus à chaque appel : un réglage changé est pris en
compte sans redémarrer le serveur. Bibliothèque standard seulement : tourne sous Windows et Linux,
sans iRacing.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .config import config
from .filet import pid_vivant
from .formats import BATCH_STATE, REPLAY_ARCHIVE, FormatError, read_file, remove_file

# Résultat d'une étape (`etapes` de chaque replay)
OK, FAILED, SKIPPED, MISSING = "ok", "echec", "ignoree", "module absent"
# Statut d'un replay
RUNNING, DONE, RETRY, ABANDONED = "en_cours", "fait", "echec", "abandonne"
SPECTATED = "spectateur"          # ma voiture n'y roule pas (iretro.trace.SpectatorReplay) : jamais retenté de lui-même
NO_RACE = "sans_course"           # replay d'une séance sans course (essais libres…) ou arrêté avant le départ : pareil
DUPLICATE = "doublon"             # course déjà filmée depuis un autre fichier de replay (iretro.same_race) : pareil
# Étapes suivies dans `progress`, dans l'ordre (la page Analyses en tire sa barre d'avancement)
PROGRESS_STEPS = ("archive", "capture", "compression", "extraction", "analyse", "telemetrie")
# Le tour du plus rapide, filmé une fois toutes les courses du lot faites : la course est déjà `fait` et le reste (iretro.lot.batch)
FASTEST_STEP = "plus_rapide"

LOCK_NAME = "lot.verrou"
JOURNAL_DIR = "journal"
JOURNAL_FORMAT = "%Y-%m-%d_%H%M"  # un journal par lot, nommé par son heure de départ (iretro.lot)
GUARD_NAME = "iretro-lot.garde"   # dans le dossier temporaire, voir _guard
STOP_NAME = "arret.demande"
LOCK_STALE_S = 12 * 3600


def max_tries() -> int:
    """Essais au plus pour une course ratée (réglage `[lot] max_essais`, relu à chaque appel)."""
    return config().lot.max_essais


# ---------------------------------------------------------------- état
def empty_state() -> dict:
    return BATCH_STATE.stamp({"dernier_lot": None, "replays": {}})


def load_state(where: str | Path) -> dict:
    """L'état du lot (`where` : le dossier `lot/` ou le fichier lui-même, `essai.json` pour un essai).
    Vide s'il n'existe pas ; un fichier abîmé (JSON invalide) est mis de côté (gardé pour diagnostic)
    et l'état repart de zéro. OSError si le fichier reste inaccessible (antivirus, fichier
    ouvert ailleurs) : il n'est surtout pas mis de côté. FormatError s'il vient d'un outil plus récent
    ou n'est pas un état du lot : il n'est jamais écrasé."""
    path = BATCH_STATE.path(where)
    try:
        data = read_file(path)
    except FileNotFoundError:
        return empty_state()
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except ValueError:
        path.replace(path.with_suffix(f".illisible-{int(time.time())}.json"))
        return empty_state()
    return BATCH_STATE.check(doc)


def save_state(where: str | Path, state: dict) -> None:
    """Écrit l'état (atomique, format et version posés)."""
    BATCH_STATE.write(where, state)


def reset_entries(names: list[str]) -> dict:
    """Un état neuf où ces replays attendent comme s'ils n'avaient jamais été analysés."""
    return BATCH_STATE.stamp({"dernier_lot": None, "replays": {n: {"essais": 0, "etapes": {}} for n in names}})


# ---------------------------------------------------------------- choix des courses
def start_of_day(ts: float) -> float:
    d = datetime.fromtimestamp(ts)
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def since(state: dict, now_ts: float) -> float:
    """Depuis quand un replay est « nouveau » : le début du dernier lot, sinon minuit."""
    return datetime.fromisoformat(state["dernier_lot"]).timestamp() if state.get("dernier_lot") else start_of_day(now_ts)


def select(replays: list[tuple[str, float]], state: dict, since_ts: float, tries: int | None = None) -> list[str]:
    """Replays à traiter, du plus ancien au plus récent.
    replays : (nom, date de modification). Nouveaux = modifiés depuis `since_ts` et jamais
    terminés ; plus ceux qui ont échoué et n'ont pas épuisé leurs essais."""
    tries = max_tries() if tries is None else tries
    chosen = []
    for name, mtime in sorted(replays, key=lambda r: r[1]):
        e = state["replays"].get(name)
        if e is None:
            if mtime >= since_ts:
                chosen.append(name)
        elif e.get("statut") not in (DONE, ABANDONED, SPECTATED, NO_RACE, DUPLICATE) and e.get("essais", 0) < tries:
            chosen.append(name)
    return chosen


# iRacing réutilise ses noms de fichiers (« rf_1600_oulton_park.rpy » revient dès que l'ancien est
# effacé) : un nom ne suffit pas à dire qu'une course est déjà analysée.
def identify(files: list[Path], state: dict, root: str | Path) -> dict[str, Path]:
    """Le nom de course de chaque replay : {nom de course: fichier}. C'est le nom du fichier, sauf si une
    autre course l'a déjà pris : il reçoit alors la date du fichier (« circuit-20261221-203000.rpy »,
    comme sa copie dans les archives), et le garde même si cette date change ensuite. Ce nom sert de clé
    dans l'état du lot et de dossier de course."""
    named = {}
    for f in files:
        try:
            named[_race_name(f, f.stat(), state, Path(root))] = f
        except OSError:           # effacé par iRacing entre-temps
            continue
    return named


def _race_name(f: Path, stat: os.stat_result, state: dict, root: Path) -> str:
    dated = dated_name(f.name, stat.st_mtime)
    if dated in state["replays"]:
        return dated
    if _same_replay(root / "courses" / f.stem, f, stat, root) is not False:
        return f.name
    for folder in sorted((root / "courses").glob(f"{glob.escape(f.stem)}-{'[0-9]' * 8}-{'[0-9]' * 6}")):
        if _same_replay(folder, f, stat, root):
            return folder.name + f.suffix
    return dated


def dated_name(name: str, mtime: float) -> str:
    p = Path(name)
    return f"{p.stem}-{datetime.fromtimestamp(mtime):%Y%m%d-%H%M%S}{p.suffix}"


def _same_replay(course: Path, f: Path, stat: os.stat_result, root: Path) -> bool | None:
    """La course rangée dans ce dossier vient-elle de ce replay ? D'après son replay.json : la taille,
    puis la date de la copie archivée (elle garde celle de l'original), et l'empreinte du contenu
    seulement si les deux ne suffisent pas. None si rien ne le dit (course jamais archivée)."""
    try:
        known = REPLAY_ARCHIVE.read(course)
    except FormatError:
        return None
    if not known or not known.get("taille") or not known.get("sha256"):
        return None
    if known["taille"] != stat.st_size:
        return False
    try:
        if abs((root / known["replay_archive"]).stat().st_mtime - stat.st_mtime) <= 2:
            return True
    except (OSError, KeyError, TypeError):
        pass
    try:
        return _known_fingerprint(str(f), stat.st_size, stat.st_mtime_ns) == known["sha256"]
    except OSError:
        return None


def fingerprint(path: str | Path) -> str:
    """Empreinte (sha256) du contenu d'un fichier."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(8 << 20):
            h.update(block)
    return h.hexdigest()


@lru_cache(maxsize=64)
def _known_fingerprint(path: str, size: int, mtime_ns: int) -> str:
    """La même, gardée tant que ni la taille ni la date du fichier ne changent : la page Analyses
    redemande la liste souvent, et un replay pèse des centaines de Mo."""
    return fingerprint(path)


def will_retry(entry: dict) -> bool:
    """Une course ratée sera retentée à la prochaine analyse."""
    return entry.get("statut") == RETRY and entry.get("essais", 0) < max_tries()


# ---------------------------------------------------------------- verrou et arrêt
def read_lock(where: str | Path) -> dict | None:
    """Le lot qui tourne, d'après son verrou (`where` : le dossier `lot/` ou le fichier) :
    {"pid", "started", "replays"} ; None s'il n'y en a pas ou s'il est abandonné (plus de 12 h, ou
    son processus n'existe plus : lot arrêté ou planté). Un ancien verrou ne contient que le pid :
    started et replays sont alors inconnus."""
    f = _lock_path(where)
    try:
        age = time.time() - f.stat().st_mtime
        text = f.read_text(encoding="utf-8")
    except OSError:
        return None
    if age >= LOCK_STALE_S:
        return None
    try:
        doc = json.loads(text)
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        doc = {"pid": int(text) if text.strip().isdigit() else None}
    if isinstance(doc.get("pid"), int) and not pid_vivant(doc["pid"]):
        return None
    replays = doc.get("replays")
    return {"pid": doc.get("pid"), "started": doc.get("started"),
            "replays": [str(r) for r in replays] if isinstance(replays, list) else []}


class Lock:
    """Empêche deux lots en même temps (un verrou de plus de 12 h est considéré abandonné).
    Il dit aussi quels replays ce lot va traiter, pour que la page Analyses montre tout de suite la
    course lancée en cours, avant même que son traitement commence (attente d'iRacing, archivage).
    SystemExit si un lot tourne déjà."""

    def __init__(self, where: str | Path, replays: list[str] | None = None):
        self.f = _lock_path(where)
        self.replays = list(replays or [])

    def __enter__(self):
        self.f.parent.mkdir(parents=True, exist_ok=True)
        with _guard(self.f):      # vérifier et poser d'un seul tenant : deux lots lancés ensemble ne passent pas tous les deux
            if read_lock(self.f) is not None:
                raise SystemExit(f"Un lot tourne déjà (verrou {self.f}).")
            self.text = json.dumps({"pid": os.getpid(), "started": datetime.now().isoformat(timespec="seconds"),
                                    "replays": self.replays, "id": uuid.uuid4().hex}, ensure_ascii=False)
            self.f.write_text(self.text, encoding="utf-8")
        return self

    def __exit__(self, *exc):
        # Seulement le sien : pris pour abandonné (PC en veille plus de 12 h), il a pu être remplacé.
        try:
            if read_file(self.f).decode("utf-8") == self.text:
                remove_file(self.f)
        except FileNotFoundError:
            pass


@contextmanager
def _guard(lock: Path):
    """Un seul programme à la fois entre ici, le temps de poser le verrou. C'est un verrou du système
    sur un fichier vide : Windows et Linux le lèvent d'eux-mêmes si le programme meurt, il n'y a donc jamais
    de garde abandonnée à deviner. Le fichier reste (le supprimer rouvrirait la course), dans le dossier
    temporaire et pas à côté du verrou : le dossier des données peut être déplacé ou vidé."""
    with (Path(tempfile.gettempdir()) / GUARD_NAME).open("a+b") as f:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)      # insiste 10 s
            except OSError:
                raise SystemExit(f"Un autre lot démarre déjà (verrou {lock}).") from None
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)      # levé à la fermeture du fichier
            yield


def touch_lock(where: str | Path) -> None:
    """Le lot vit : la date de son verrou est rafraîchie (sinon, au-delà de 12 h, un lot encore en
    route serait pris pour un lot mort et le suivant fermerait son simulateur en pleine capture)."""
    try:
        os.utime(_lock_path(where))
    except OSError:
        pass


def runs(lot_dir: str | Path) -> list[tuple[datetime, datetime]]:
    """Les lots qui ont démarré, d'après leurs journaux : (début, dernière ligne écrite)."""
    found = []
    for f in (Path(lot_dir) / JOURNAL_DIR).glob("*.log"):
        try:
            found.append((datetime.strptime(f.stem, JOURNAL_FORMAT), datetime.fromtimestamp(f.stat().st_mtime)))
        except (ValueError, OSError):     # un autre fichier, ou effacé entre-temps
            continue
    return sorted(found)


def stop_file(lot_dir: str | Path) -> Path:
    """La demande d'arrêt : posée par la page Analyses, lue par le lot chaque seconde."""
    return Path(lot_dir) / STOP_NAME


def _lock_path(where: str | Path) -> Path:
    where = Path(where)
    return where if where.name == LOCK_NAME else where / LOCK_NAME


__all__ = ["OK", "FAILED", "SKIPPED", "MISSING", "RUNNING", "DONE", "RETRY", "ABANDONED", "SPECTATED", "NO_RACE", "DUPLICATE", "PROGRESS_STEPS", "FASTEST_STEP",
           "LOCK_NAME", "STOP_NAME", "LOCK_STALE_S", "max_tries", "empty_state", "load_state", "save_state",
           "reset_entries", "start_of_day", "since", "select", "identify", "dated_name", "fingerprint", "will_retry", "read_lock", "Lock", "touch_lock", "runs", "stop_file"]
