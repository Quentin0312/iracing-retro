"""Vue « Analyses » de l'appli : ce que le PC analyse, ce qui attend, l'historique, les réglages.

Calculée par le serveur local (`GET /api/analyses`) à partir de `lot/etat.json` (où en est chaque
replay), de `lot/analysis_settings.json` (l'analyse de chaque nuit), de la liste des replays d'iRacing
et de l'espace disque. Rien n'y est mis en forme : pas de texte, pas de couleur ; l'appli écrit les
libellés en français. Schéma : docs/schemas/analyses-view.schema.json ; page : docs/format-analyses.md.

Les heures sont celles du PC, sans fuseau (comme `lot/etat.json`) : « 2026-12-20T23:45:00 ».

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import shutil
import statistics
from datetime import datetime, timedelta
from pathlib import Path

from . import lot
from .formats import ANALYSIS_SETTINGS, INDEX

FORMAT = "iretro.analyses-view"
VERSION = "1.3"   # 1.1 : running.step, l'étape réelle du lot ; 1.2 : running.stopping ; 1.3 : resettable
DEFAULT_DURATION_MIN = 35.0    # tant qu'aucune course n'a été analysée sur ce PC
MAX_NIGHTS = 10                # nuits gardées dans l'historique
SAMPLE_COURSES = 20            # courses mesurées pour estimer la place d'une course
DATA_ONLY_MIN = 3.0            # une course déjà filmée et montée : seules les données sont refaites
COMPRESSION_MIN = 4.0          # compression de la course entière, si elle reste à faire
# Part de chaque étape du lot dans une analyse complète (lot.ETAPES_AVANCEMENT), pour que la barre
# suive les étapes réelles : filmer la course dans iRacing est de loin le plus long.
STEP_WEIGHTS = {"archive": 0.03, "capture": 0.70, "compression": 0.12, "extraction": 0.07, "analyse": 0.05, "telemetrie": 0.03}
DEFAULT_SETTINGS = {"nightly": False, "time": "00:00", "shutdown": False}


# ---------------------------------------------------------------- réglages
def read_settings(root: Path) -> dict:
    doc = ANALYSIS_SETTINGS.read(root / "lot") or {}
    time_ = doc.get("time")
    ok = isinstance(time_, str) and len(time_) == 5 and time_[2] == ":" and time_[:2].isdigit() and time_[3:].isdigit()
    return {"nightly": bool(doc.get("nightly", DEFAULT_SETTINGS["nightly"])),
            "time": time_ if ok else DEFAULT_SETTINGS["time"],
            "shutdown": bool(doc.get("shutdown", DEFAULT_SETTINGS["shutdown"]))}


def write_settings(root: Path, settings: dict) -> dict:
    ANALYSIS_SETTINGS.write(root / "lot", settings)
    return read_settings(root)


# ---------------------------------------------------------------- petites fonctions pures
def typical_duration_min(state: dict) -> float:
    """Durée habituelle d'une analyse : la médiane de celles déjà faites sur ce PC."""
    done = [e["duree_min"] for e in state["replays"].values()
            if e.get("statut") == "fait" and isinstance(e.get("duree_min"), (int, float)) and e["duree_min"] > 0]
    return float(statistics.median(done)) if done else DEFAULT_DURATION_MIN


def duration_of(root: Path, name: str, typical: timedelta) -> timedelta:
    """Temps que l'analyse de cette course demandera : la durée habituelle si iRacing doit la filmer,
    quelques minutes seulement si elle est déjà filmée et montée (on ne refait alors que les données)."""
    folder = root / "courses" / Path(name).stem
    if (folder / "moments.json").exists() and lot.course_filmee(folder):
        return timedelta(minutes=DATA_ONLY_MIN + (COMPRESSION_MIN if lot.a_compresser(folder) else 0))
    return typical


def next_run(now: datetime, at: str) -> datetime:
    """Prochain passage de l'analyse de chaque nuit à l'heure `at` (« HH:MM »)."""
    hour, minute = int(at[:2]), int(at[3:])
    run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return run if run > now else run + timedelta(days=1)


def night_of(moment: datetime) -> str:
    """La nuit d'un instant : avant midi, c'est encore la nuit commencée la veille."""
    return (moment - timedelta(hours=12)).date().isoformat()


def guess_track(stem: str, tracks: list[str]) -> str | None:
    """Le circuit d'un replay d'après son nom de fichier, parmi ceux de mes courses déjà analysées
    (« rf_1600_oulton_park9 » → « Oulton Park Circuit » : le nom du replay omet souvent « Circuit »)."""
    def key(text: str) -> str:
        return "".join(c for c in text.lower() if c.isalnum())

    name = key(stem)
    best, best_len = None, 0
    for track in tracks:
        words = [w for w in track.lower().split() if w != "circuit"]
        for candidate in (key(track), key(" ".join(words))):
            if len(candidate) >= 4 and candidate in name and len(candidate) > best_len:
                best, best_len = track, len(candidate)
    return best


def step_progress(progress: dict | None, now: datetime, own: timedelta) -> tuple[float, dict | None] | None:
    """Avancement d'après les étapes réelles que le lot écrit dans etat.json (`progress`, voir
    docs/format-lot-etat.md) : la part des étapes finies ou passées, plus, pour l'étape en cours, le temps
    déjà passé rapporté à sa part de la durée prévue (sans jamais la finir avant que le lot ne le dise).
    Renvoie (avancement, étape) ; None si le lot n'a encore rien écrit."""
    if not isinstance(progress, dict):
        return None
    steps = list(lot.ETAPES_AVANCEMENT)
    finished = progress.get("finished") or {}
    current = progress.get("current") if progress.get("current") in steps else None
    if current is None and not finished:
        return None
    # Une étape sans objet (course déjà filmée) n'apparaît pas : tout ce qui précède l'étape en cours est passé.
    last = max((steps.index(x) for x in finished if x in steps), default=-1)
    upto = steps.index(current) if current else last + 1
    value = sum(STEP_WEIGHTS[x] for x in steps[:upto])
    if current:
        try:
            since = datetime.fromisoformat(progress.get("current_since") or "")
            share = (now - since) / (own * STEP_WEIGHTS[current])
        except (ValueError, ZeroDivisionError):
            share = 0.0
        value += STEP_WEIGHTS[current] * min(0.9, max(0.0, share))
    step = {"id": current, "index": steps.index(current) + 1, "count": len(steps)} if current else None
    return min(0.99, value), step


def failure_reason(entry: dict) -> str:
    """Pourquoi une analyse a échoué, en un mot que l'appli sait dire (la première étape en échec)."""
    steps = entry.get("etapes", {})
    for step, reason in (("archive", "copy"), ("retro", "filming"), ("course", "filming"), ("compression", "compression"),
                         ("extraction", "data"), ("analyse", "data"), ("telemetrie", "data")):
        if steps.get(step) == lot.ECHEC:
            return reason
    return "unknown"


def resettable(root: Path, state: dict, replays: list[tuple[str, float]] | None) -> list[str]:
    """Les replays que « Supprimer toutes les analyses » remet à analyser : ceux déjà passés par
    l'analyse (une entrée dans lot/etat.json ou un dossier de course) et encore présents dans le
    dossier des replays d'iRacing. Une course dont le replay n'y est plus n'est pas touchée : elle ne
    pourrait pas être refaite."""
    courses = Path(root) / "courses"
    return [name for name, _ in sorted(replays or [], key=lambda r: r[1])
            if name in state["replays"] or (courses / Path(name).stem).is_dir()]


def course_capacity(root: Path, free_gb: float) -> int | None:
    """Combien de courses tiennent encore sur le disque, d'après la taille des dernières analysées."""
    courses = root / "courses"
    if not courses.is_dir():
        return None
    folders = sorted((d for d in courses.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True)[:SAMPLE_COURSES]
    sizes = [sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) for d in folders]
    sizes = [s for s in sizes if s > 0]
    if not sizes:
        return None
    return int(free_gb * 1e9 // statistics.mean(sizes))


# ---------------------------------------------------------------- la vue
def build(root: Path, now: datetime | None = None, *, replays: list[tuple[str, float]] | None = None,
          free_bytes: int | None = None, can_run: bool = False) -> dict:
    """La vue complète. `replays` : (nom du fichier, date de modification) des replays d'iRacing."""
    root = Path(root)
    now = now or datetime.now()
    state = lot.charger_etat(root / "lot" / "etat.json")
    settings = read_settings(root)
    duration = timedelta(minutes=typical_duration_min(state))
    index = INDEX.read(root / "courses") or {"courses": []}
    courses = {c["id"]: c for c in index["courses"]}
    tracks = sorted({str(c["circuit"]) for c in index["courses"] if c.get("circuit")})
    free = shutil.disk_usage(root if root.exists() else root.parent).free if free_bytes is None else free_bytes

    def label(name: str) -> tuple[str | None, str | None]:
        """(circuit, date) d'une course par son nom de replay : celles de mes courses, sinon une estimation."""
        c = courses.get(Path(name).stem)
        if c:
            return (str(c["circuit"]) if c.get("circuit") else None), c.get("date")
        return guess_track(Path(name).stem, tracks), None

    stamps = dict(replays or [])

    def stamp_iso(name: str) -> str | None:
        return datetime.fromtimestamp(stamps[name]).isoformat(timespec="seconds") if name in stamps else None

    # Ce qui tourne : le verrou du lot, qui dit aussi quels replays il traite. La course en cours est
    # celle que le lot marque « en_cours » ; avant qu'il y arrive (il démarre, il attend qu'iRacing
    # soit fermé), c'est la première de son verrou.
    lock = lot.lire_verrou(root / "lot" / "lot.verrou")
    running = None
    current = None
    if lock is not None:
        mine = set(lock["replays"])
        active = [(n, e) for n, e in state["replays"].items() if e.get("statut") == "en_cours" and e.get("dernier_essai")
                  and (not mine or n in mine)]
        if active:
            current = max(active, key=lambda ne: ne[1]["dernier_essai"])
        elif lock["started"] and not any(str(state["replays"].get(n, {}).get("dernier_essai") or "") >= lock["started"]
                                         for n in lock["replays"]) and lock["replays"]:
            # Le lot n'a encore commencé aucune course : c'est la première qui démarre. (Plus tard, entre
            # deux courses ou après un arrêt faute de place, on ne devine pas : la barre reste sans nom.)
            current = (lock["replays"][0], {})
        lock_time = datetime.fromisoformat(lock["started"]) if lock["started"] else now
        started = datetime.fromisoformat(current[1]["dernier_essai"]) if current and current[1].get("dernier_essai") else lock_time
        own = duration_of(root, current[0], duration) if current else duration
        ready = max(started + own, now + timedelta(minutes=1))
        elapsed = (now - started) / own
        track, date = label(current[0]) if current else (None, None)
        value, step = round(min(0.95, max(0.02, elapsed)), 2), None
        real = step_progress(current[1].get("progress"), now, own) if current and current[1].get("statut") == "en_cours" else None
        if real is not None:
            value, step = round(max(0.01, real[0]), 2), real[1]
        running = {"id": Path(current[0]).stem if current else None, "track": track,
                   "date": date or (stamp_iso(current[0]) if current else None),
                   "progress": value, "step": step, "ready_at": ready.isoformat(timespec="seconds"),
                   "stopping": (root / "lot" / "arret.demande").exists()}

    # Ce qui attend : ce que le lot de cette nuit prendrait, du plus ancien au plus récent.
    since = datetime.fromisoformat(state["dernier_lot"]).timestamp() if state.get("dernier_lot") else lot.debut_du_jour(now.timestamp())
    picked = lot.selectionner(list(replays or []), state, since)
    pending = [n for n in picked if not (current and n == current[0])]
    scheduled = next_run(now, settings["time"]) if settings["nightly"] else None
    base = datetime.fromisoformat(running["ready_at"]) if running else (scheduled or now)
    queue = []
    for name in pending:
        track, date = label(name)
        base += duration_of(root, name, duration)
        queue.append({"id": Path(name).stem, "file": name, "track": track,
                      "date": date or stamp_iso(name),
                      "ready_at": base.isoformat(timespec="seconds")})
    waiting = len(queue) + (1 if running else 0)
    auto_ready = (datetime.fromisoformat(queue[-1]["ready_at"]) if queue else datetime.fromisoformat(running["ready_at"])) if scheduled and waiting else None

    # L'historique : une ligne par nuit, d'après le dernier essai de chaque replay.
    nights: dict[str, list[dict]] = {}
    for name, e in state["replays"].items():
        if not e.get("dernier_essai") or e.get("statut") not in ("fait", "echec", "abandonne"):
            continue
        status = {"fait": "ready", "echec": "failed", "abandonne": "abandoned"}[e["statut"]]
        track, date = label(name)
        race = {"id": Path(name).stem, "track": track, "date": date or e["dernier_essai"], "status": status}
        if status != "ready":
            race["reason"] = failure_reason(e)
            race["will_retry"] = status == "failed" and e.get("essais", 0) < lot.MAX_ESSAIS
        nights.setdefault(night_of(datetime.fromisoformat(e["dernier_essai"])), []).append(race)
    history = [{"night": n, "races": sorted(r, key=lambda x: str(x["date"]))} for n, r in sorted(nights.items(), reverse=True)[:MAX_NIGHTS]]

    free_gb = round(free / 1e9, 1)
    return {"format": FORMAT, "version": VERSION, "generated_at": now.isoformat(timespec="seconds"), "can_run": can_run,
            "disk": {"free_gb": free_gb, "races_left": course_capacity(root, free_gb)},
            "running": running, "queue": queue, "resettable": len(resettable(root, state, replays)),
            "auto": {**settings, "next_run": scheduled.isoformat(timespec="seconds") if scheduled else None,
                     "ready_at": auto_ready.isoformat(timespec="seconds") if auto_ready else None},
            "history": history}
