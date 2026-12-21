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

import json
import os
import time
from datetime import datetime
from pathlib import Path

from .config import config
from .filet import pid_vivant
from .formats import BATCH_STATE

# Résultat d'une étape (`etapes` de chaque replay)
OK, FAILED, SKIPPED, MISSING = "ok", "echec", "ignoree", "module absent"
# Statut d'un replay
RUNNING, DONE, RETRY, ABANDONED = "en_cours", "fait", "echec", "abandonne"
# Étapes suivies dans `progress`, dans l'ordre (la page Analyses en tire sa barre d'avancement)
PROGRESS_STEPS = ("archive", "capture", "compression", "extraction", "analyse", "telemetrie")

LOCK_NAME = "lot.verrou"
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
    et l'état repart de zéro. OSError si le fichier est momentanément inaccessible (antivirus, fichier
    ouvert ailleurs) : il n'est surtout pas mis de côté. FormatError s'il vient d'un outil plus récent
    ou n'est pas un état du lot : il n'est jamais écrasé."""
    path = BATCH_STATE.path(where)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return empty_state()
    try:
        doc = json.loads(text)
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
        elif e.get("statut") not in (DONE, ABANDONED) and e.get("essais", 0) < tries:
            chosen.append(name)
    return chosen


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
        if read_lock(self.f) is not None:
            raise SystemExit(f"Un lot tourne déjà (verrou {self.f}).")
        doc = {"pid": os.getpid(), "started": datetime.now().isoformat(timespec="seconds"), "replays": self.replays}
        self.f.parent.mkdir(parents=True, exist_ok=True)
        self.f.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        return self

    def __exit__(self, *exc):
        self.f.unlink(missing_ok=True)


def touch_lock(where: str | Path) -> None:
    """Le lot vit : la date de son verrou est rafraîchie (sinon, au-delà de 12 h, un lot encore en
    route serait pris pour un lot mort et le suivant fermerait son simulateur en pleine capture)."""
    try:
        os.utime(_lock_path(where))
    except OSError:
        pass


def stop_file(lot_dir: str | Path) -> Path:
    """La demande d'arrêt : posée par la page Analyses, lue par le lot chaque seconde."""
    return Path(lot_dir) / STOP_NAME


def _lock_path(where: str | Path) -> Path:
    where = Path(where)
    return where if where.name == LOCK_NAME else where / LOCK_NAME


__all__ = ["OK", "FAILED", "SKIPPED", "MISSING", "RUNNING", "DONE", "RETRY", "ABANDONED", "PROGRESS_STEPS",
           "LOCK_NAME", "STOP_NAME", "LOCK_STALE_S", "max_tries", "empty_state", "load_state", "save_state",
           "reset_entries", "start_of_day", "since", "select", "will_retry", "read_lock", "Lock", "touch_lock", "stop_file"]
