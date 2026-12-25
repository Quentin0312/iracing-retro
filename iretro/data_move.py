"""Déplacer le dossier des données (iRacingRetro/) : la page Réglages, « Déplacer ».

Garantie : à tout moment, un dossier complet existe et le réglage `[dossiers] sorties` le désigne.
L'ancien dossier n'est vidé qu'une fois la copie contrôlée et le réglage changé.

- Même disque : un renommage, immédiat.
- Autre disque : place vérifiée, copie, contrôle (l'empreinte de chaque fichier est relue sur le
  nouveau disque), changement du réglage, puis suppression de l'ancien dossier.

Une note (`deplacement.json`, à côté de config.toml) dit ce qui est en route. `recover()`, au démarrage
du serveur et du lot, termine ou annule un déplacement coupé (appli fermée, courant coupé) :

    copie pas finie                  la copie partielle est effacée, l'ancien dossier sert toujours
    renommé, réglage pas encore écrit   le réglage est écrit
    réglage changé, ancien pas vidé     l'ancien dossier finit d'être vidé

Le verrou du lot est tenu pendant tout le déplacement : aucune analyse ne démarre, même celle de la nuit.
Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import batch_state
from .config import SETTINGS_DIR_NAME, ErreurConfig, config, write_setting
from .formats import REPLACE_FOR_S, read_file, remove_file, retry_while_locked, write_bytes_atomic
from .remote.one_send import stop_running

FOLDER_NAME = SETTINGS_DIR_NAME          # le dossier des données s'appelle toujours iRacingRetro
NOTE_NAME = "deplacement.json"
BUSY_NAME = "deplacement.verrou"         # tenu par le processus qui déplace (ou reprend), voir _Busy
MARKER = ".copie-en-cours"               # dans le nouveau dossier tant que la copie n'est pas la bonne
CHUNK = 8 << 20
MARGIN_BYTES = 1 << 30                   # place gardée libre sur le nouveau disque


class MoveError(Exception):
    """Un déplacement refusé ou arrêté ; le message se montre tel quel."""


class _Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Plan:
    source: Path
    target: Path
    size_bytes: int
    same_disk: bool


# ---------------------------------------------------------------- fichiers
def target_for(chosen: Path) -> Path:
    """Le dossier créé dans celui qu'on choisit : toujours un iRacingRetro à lui seul, pour ne jamais
    mêler les données à d'autres fichiers."""
    return chosen if chosen.name.lower() == FOLDER_NAME.lower() else chosen / FOLDER_NAME


def _refuse(error: OSError) -> None:
    raise error


def _is_link(path: Path) -> bool:
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()   # is_junction : Python 3.12


def inventory(root: Path) -> dict[str, tuple[int, int]]:
    """Tous les fichiers de `root` : chemin relatif -> (taille, date). Sans le verrou du lot, qui ne se
    copie pas. Un lien vers un autre endroit est refusé : le copier ou le suivre surprendrait."""
    found = {}
    for folder, dirs, names in os.walk(root, onerror=_refuse):
        for name in (*dirs, *names):
            path = Path(folder) / name
            if _is_link(path):
                raise MoveError(f"Le dossier contient un raccourci vers un autre endroit : {path}")
        for name in names:
            path = Path(folder) / name
            if path == root / "lot" / batch_state.LOCK_NAME:
                continue
            st = path.stat()
            found[path.relative_to(root).as_posix()] = (st.st_size, st.st_mtime_ns)
    return found


def _existing(path: Path) -> Path:
    return next(p for p in (path, *path.parents) if p.exists())


def _same_disk(a: Path, b: Path) -> bool:
    return _existing(a).stat().st_dev == _existing(b).stat().st_dev


def _open(path: Path, mode: str):
    return retry_while_locked(lambda: open(path, mode), REPLACE_FOR_S)


def _hash(path: Path, tick: Callable[[int], None]) -> str:
    h = hashlib.blake2b()
    with _open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
            tick(len(chunk))
    return h.hexdigest()


def _copy(source: Path, target: Path, tick: Callable[[int], None]) -> str:
    """Copie un fichier jusque sur le disque ; rend l'empreinte de ce qui a été lu."""
    target.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.blake2b()
    with _open(source, "rb") as src, _open(target, "wb") as dst:
        while chunk := src.read(CHUNK):
            h.update(chunk)
            dst.write(chunk)
            tick(len(chunk))
        dst.flush()
        os.fsync(dst.fileno())
    retry_while_locked(lambda: shutil.copystat(source, target), REPLACE_FOR_S)
    return h.hexdigest()


def _prune(root: Path) -> None:
    """Retire les dossiers vides de `root`, lui compris. Un dossier qui contient encore quelque chose reste."""
    for folder, _dirs, _files in os.walk(root, topdown=False):
        try:
            os.rmdir(folder)
        except OSError:
            pass


def _rename_folder(source: Path, target: Path) -> None:
    try:                                     # une vidéo qu'on vient de fermer peut rester ouverte un instant
        retry_while_locked(lambda: os.rename(source, target), REPLACE_FOR_S)
    except PermissionError as e:             # Windows : un fichier du dossier est encore ouvert
        raise MoveError("Un fichier du dossier est ouvert dans un autre programme : ferme-le, puis recommence.") from e


# ---------------------------------------------------------------- note de reprise
def note_path() -> Path:
    fichier = config().fichier
    if fichier is None:
        raise MoveError("Le fichier de réglages n'a pas pu être créé.")
    return fichier.parent / NOTE_NAME


class _Busy:
    """Un seul processus à la fois déplace ou reprend : un second serveur lancé pendant une copie ne doit
    pas la prendre pour un déplacement coupé. Verrou du système sur un fichier, rendu par Windows ou Linux
    dès que le processus disparaît, même tué ; un numéro de processus, lui, peut être redonné à un autre."""

    def __init__(self):
        self.path = note_path().with_name(BUSY_NAME)
        self.file = open(self.path, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise MoveError("Un déplacement est déjà en cours.") from None

    def release(self) -> None:
        self.file.close()
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass                             # repris à l'instant par un autre processus


def _folder_id(folder: Path) -> int | None:
    """Le numéro du dossier sur son disque : il le garde quand on le renomme."""
    try:
        return folder.stat().st_ino or None
    except OSError:
        return None


def _write_note(plan: Plan, phase: str) -> None:
    doc = {"phase": phase, "source": str(plan.source), "target": str(plan.target), "at_ns": time.time_ns(),
           "pid": os.getpid(), "folder_id": _folder_id(plan.source)}
    write_bytes_atomic(note_path(), json.dumps(doc).encode("utf-8"))


def _switch(target: Path) -> None:
    """Le réglage désigne le nouveau dossier. Une erreur survenue une fois le fichier écrit ne compte pas."""
    try:
        write_setting("dossiers", "sorties", str(target))
    except (OSError, ErreurConfig):
        if not _in_use(target):
            raise


def _in_use(folder: Path) -> bool:
    """Le réglage désigne-t-il ce dossier ?"""
    return config().sorties.resolve() == folder.resolve()


def _empty_old(source: Path, target: Path, copied: Callable[[str, tuple[int, int]], bool]) -> list[str]:
    """Vide l'ancien dossier après le changement de réglage. Un fichier que `copied(chemin, (taille, date))`
    ne reconnaît pas (modifié ou ajouté depuis), ou absent du nouveau dossier, reste. Rend ce qui n'a pas été supprimé."""
    left, end = [], time.monotonic() + REPLACE_FOR_S      # un seul délai pour tous les fichiers occupés
    for rel, stat in inventory(source).items():
        try:
            if not copied(rel, stat) or (target / rel).stat().st_size != stat[0]:
                left.append(rel)
            else:
                retry_while_locked((source / rel).unlink, end - time.monotonic())
        except OSError:
            left.append(rel)
    return left


def _drop_copy(target: Path) -> None:
    """Efface une copie pas finie : seulement un dossier que ce module a créé (marqueur)."""
    retry_while_locked(lambda: _try_drop_copy(target), REPLACE_FOR_S)


def _try_drop_copy(target: Path) -> None:
    if (target / MARKER).is_file():
        for path in target.iterdir():   # le marqueur en dernier : une coupure ici se reprend aussi
            if path.name != MARKER:
                shutil.rmtree(path) if path.is_dir() else path.unlink()
        (target / MARKER).unlink()
        _prune(target)


def _drop_dead_lock(source: Path, pid: int) -> None:
    """Retire le verrou du déplacement coupé (jamais celui d'une analyse lancée depuis)."""
    lock = source / "lot" / batch_state.LOCK_NAME
    try:
        if json.loads(lock.read_text(encoding="utf-8")).get("pid") == pid:
            lock.unlink()
    except (OSError, ValueError, AttributeError):
        pass


def recover(say: Callable[[str], None] = print) -> None:
    """Termine ou annule un déplacement coupé. Appelé au démarrage du serveur et du lot, avant de lire les données."""
    busy = None
    try:
        note = note_path()
        if not note.is_file():
            return
        try:
            busy = _Busy()
        except MoveError:
            return say("Déplacement en cours dans une autre fenêtre de l'appli : laissé tranquille.")
        doc = json.loads(read_file(note))
        source, target, at_ns = Path(doc["source"]), Path(doc["target"]), int(doc["at_ns"])
        if doc["phase"] == "rename":
            # Le renommage a eu lieu si le nouveau dossier est l'ancien (même numéro), ou si l'ancien n'existe
            # plus. Un dossier rempli ne prouve rien : un autre programme a pu y écrire.
            same = doc.get("folder_id") is not None and _folder_id(target) == doc["folder_id"]
            if target.is_dir() and (same or not source.exists()):
                if not _in_use(target):
                    _switch(target)
                _drop_dead_lock(target, doc["pid"])
                say(f"Déplacement terminé : {target}")
            else:
                _drop_dead_lock(source, doc["pid"])
        elif _in_use(target):
            remove_file(target / MARKER)
            if source.is_dir():
                _empty_old(source, target, lambda rel, stat: stat[1] <= at_ns)
                _drop_dead_lock(source, doc["pid"])
                _prune(source)
            say(f"Déplacement terminé : {target}")
        else:
            _drop_copy(target)
            _drop_dead_lock(source, doc["pid"])
            say(f"Déplacement interrompu, copie effacée ; les données sont toujours dans {source}")
        remove_file(note)
    except (OSError, ValueError, KeyError, TypeError, MoveError, ErreurConfig) as e:
        say(f"Reprise du déplacement impossible, nouvel essai au prochain démarrage : {e}")
    finally:
        if busy is not None:
            busy.release()


# ---------------------------------------------------------------- le déplacement
class Mover:
    """Le déplacement en cours, un seul à la fois, dans un fil à part ; la page en suit l'avancement.

    `release()` : le serveur ferme son journal (sous Windows, un fichier ouvert empêche de renommer ou de
    vider son dossier). `attach(dossier)` : il le rouvre dans ce dossier, et le sert."""

    def __init__(self, release: Callable[[], None] = lambda: None, attach: Callable[[Path], None] = lambda root: None):
        self.release, self.attach = release, attach
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._plan: Plan | None = None
        self._busy: _Busy | None = None
        self._phase = "copy"
        self._done = self._total = 0
        self.error: str | None = None      # pourquoi le dernier déplacement n'a pas abouti

    @property
    def active(self) -> bool:
        return self._thread is not None

    def state(self) -> dict | None:
        """Où en est le déplacement, pour la page ; None si rien ne se déplace."""
        with self._lock:
            if self._thread is None or self._plan is None:
                return None
            return {"target": str(self._plan.target), "phase": self._phase,
                    "progress": round(min(1.0, self._done / self._total), 3) if self._total else 0.0,
                    "can_cancel": self._phase in ("copy", "check") and not self._cancel.is_set()}

    def plan(self, source: Path, chosen: str) -> Plan:
        """Vérifie un déplacement sans rien changer. MoveError dit pourquoi il est refusé."""
        source = source.resolve()
        folder = Path(chosen.strip())
        if not chosen.strip() or not folder.is_absolute():
            raise MoveError("Choisis un dossier avec son chemin complet.")
        try:
            return self._plan_for(source, folder)
        except OSError as e:
            raise MoveError(f"Le dossier ne se lit pas : {e}") from e

    @staticmethod
    def _plan_for(source: Path, folder: Path) -> Plan:
        if not folder.is_dir():
            raise MoveError(f"Ce dossier n'existe pas : {folder}")
        target = target_for(folder.resolve())
        if target == source:
            raise MoveError("Tes données sont déjà dans ce dossier.")
        if target.is_relative_to(source) or source.is_relative_to(target):
            raise MoveError("Choisis un dossier en dehors du dossier actuel.")
        if target.exists() and (not target.is_dir() or any(target.iterdir())):
            raise MoveError(f"Il y a déjà des fichiers dans {target}.")
        size = sum(s for s, _ in inventory(source).values()) if source.is_dir() else 0
        same = _same_disk(source, target)
        free = shutil.disk_usage(_existing(target)).free
        if not same and free < size + MARGIN_BYTES:
            raise MoveError(f"Pas assez de place : il faut {_gb(size + MARGIN_BYTES)} Go, il en reste {_gb(free)}.")
        return Plan(source, target, size, same)

    def start(self, source: Path, chosen: str) -> Plan:
        plan = self.plan(source, chosen)
        if any((plan.source / "etat").glob("lanceur-*.py")):
            # Windows doit encore remettre un réglage d'iRacing par ce chemin (iretro.filet).
            raise MoveError("Un réglage d'iRacing attend d'être remis en place : redémarre le PC, puis recommence.")
        with self._lock:
            if self._thread is not None:
                raise MoveError("Un déplacement est déjà en cours.")
            try:
                lock = batch_state.Lock(plan.source / "lot").__enter__()
            except SystemExit:
                raise MoveError("Une analyse est en cours : attends la fin, puis recommence.") from None
            except OSError as e:
                raise MoveError(f"Le dossier actuel ne s'écrit pas : {e}") from e
            try:
                self._busy = _Busy()
            except (MoveError, OSError):
                lock.__exit__(None, None, None)
                raise MoveError("Un déplacement est déjà en cours.") from None
            if note_path().exists():         # l'écraser ferait oublier où sont les données
                self._busy.release()
                self._busy = None
                lock.__exit__(None, None, None)
                raise MoveError("Le déplacement précédent n'est pas terminé : redémarre l'appli, puis recommence.")
            if not stop_running():           # il lit les vidéos ; le verrou du lot empêche le suivant de partir
                self._busy.release()
                self._busy = None
                lock.__exit__(None, None, None)
                raise MoveError("Un envoi vers la page web est en cours : recommence dans un instant.")
            self._cancel.clear()
            self.error, self._plan, self._phase = None, plan, "copy"
            self._done, self._total = 0, 2 * plan.size_bytes
            self._thread = threading.Thread(target=self._run, args=(plan, lock), name="deplacement", daemon=True)
            self._thread.start()
        return plan

    def cancel(self) -> None:
        self._cancel.set()

    def wait(self, timeout_s: float | None = None) -> None:
        if (t := self._thread) is not None:
            t.join(timeout_s)

    # ------------------------------------------------------------ dans le fil
    def _run(self, plan: Plan, lock: batch_state.Lock) -> None:
        error = None
        try:
            if plan.same_disk:
                self._rename(plan, lock)
            else:
                error = self._copy_all(plan, lock)
        except _Cancelled:
            pass
        except (MoveError, ErreurConfig) as e:
            error = str(e)
        except OSError as e:
            error = "Le disque est plein." if e.errno == errno.ENOSPC else f"Le déplacement s'est arrêté : {e}"
        except Exception as e:  # noqa: BLE001 : le fil ne doit jamais laisser la page « en cours »
            error = f"Le déplacement s'est arrêté : {e}"
        finally:
            try:
                lock.__exit__(None, None, None)
                if _in_use(plan.target):
                    _prune(plan.source)
            except (OSError, ErreurConfig):
                pass
            if self._busy is not None:
                self._busy.release()
            with self._lock:
                self.error = error
                self._thread, self._busy = None, None

    def _rename(self, plan: Plan, lock: batch_state.Lock) -> None:
        self._set("finish")
        self.release()
        folder = plan.source                 # là où sont les données
        try:
            _write_note(plan, "rename")
            try:
                if plan.target.exists():
                    plan.target.rmdir()      # vide, vérifié ; sous Windows il ne doit pas exister
                _rename_folder(plan.source, plan.target)
                folder = plan.target
            except BaseException:
                remove_file(note_path())
                raise
            try:
                _switch(plan.target)
            except BaseException:
                # Si le réglage ne se lit plus ou si le dossier ne revient pas, la note reste : recover() finira.
                if not _in_use(plan.target):
                    _rename_folder(plan.target, plan.source)
                    folder = plan.source
                    remove_file(note_path())
                    raise
            remove_file(note_path())
        finally:
            lock.f = folder / "lot" / batch_state.LOCK_NAME
            self.attach(folder)

    def _copy_all(self, plan: Plan, lock: batch_state.Lock) -> str | None:
        """Copie, contrôle, bascule, puis vide l'ancien. Rend un avertissement si l'ancien n'a pas pu l'être."""
        source, target = plan.source, plan.target
        copied: dict[str, tuple[int, int]] = {}
        released = False

        def tick(n: int) -> None:
            self._done += n
            if self._cancel.is_set():
                raise _Cancelled

        try:
            _write_note(plan, "copy")
            target.mkdir(parents=True, exist_ok=True)
            (target / MARKER).write_text("Copie en cours : ce dossier n'est pas encore utilisé.\n", encoding="utf-8")
            for turn in range(3):
                if turn == 1:                # reste le journal du serveur : fermé, puis recopié s'il a changé
                    self.release()
                    released = True
                now = inventory(source)
                todo = [rel for rel, stat in now.items() if copied.get(rel) != stat]
                for rel in set(copied) - set(now):
                    (target / rel).unlink(missing_ok=True)
                    del copied[rel]
                if turn and not todo:
                    break
                self._set("copy")
                hashes = {}
                for rel in todo:
                    batch_state.touch_lock(lock.f)      # le verrou reste jeune, même si la copie dure des heures
                    hashes[rel] = _copy(source / rel, target / rel, tick)
                self._set("check")
                for rel in todo:
                    batch_state.touch_lock(lock.f)
                    if _hash(target / rel, tick) != hashes[rel]:
                        raise MoveError(f"La copie de {rel} est abîmée : rien n'a été changé.")
                    copied[rel] = now[rel]
            else:
                raise MoveError("Des fichiers changent pendant la copie : ferme les autres programmes, puis recommence.")
            if self._cancel.is_set():
                raise _Cancelled
            self._set("finish")
            _write_note(plan, "copy")        # l'heure du contrôle, pour recover()
            _switch(target)
        except BaseException:
            try:
                if not _in_use(target):
                    _drop_copy(target)
                    remove_file(note_path())
            except (OSError, ErreurConfig):
                pass                         # la note reste : recover() finira d'effacer la copie
            if released:
                self.attach(source)
            raise
        self.attach(target)
        remove_file(target / MARKER)
        left = _empty_old(source, target, lambda rel, stat: copied.get(rel) == stat)
        remove_file(note_path())
        if not left:
            return None
        what = "un fichier reste" if len(left) == 1 else f"{len(left)} fichiers restent"
        return f"Tes données sont déplacées, mais {what} dans {source}."

    def _set(self, phase: str) -> None:
        with self._lock:
            self._phase = phase


def _gb(size: int) -> str:
    return f"{size / 1e9:.1f}".replace(".", ",")
