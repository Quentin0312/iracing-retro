"""Vue « Analyses » de l'appli : ce que le PC analyse, ce qui attend, l'historique, les réglages.

Calculée par le serveur local (`GET /api/analyses`) à partir de `lot/etat.json` (où en est chaque
replay, lu par `iretro.batch_state`, l'interface publique du lot : jamais par `iretro.lot`), de `lot/analysis_settings.json` (l'analyse de chaque nuit), de la liste des replays d'iRacing
et de l'espace disque. Rien n'y est mis en forme : pas de texte, pas de couleur ; l'appli écrit les
libellés en français. Schéma : docs/schemas/analyses-view.schema.json ; page : docs/format-analyses.md.

Les heures sont celles du PC, sans fuseau (comme `lot/etat.json`) : « 2026-12-20T23:45:00 ».

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import shutil
import statistics
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from . import batch_state
from .formats import ANALYSIS_SETTINGS, INDEX, IRACING_LAPS, is_filmed, needs_compression

FORMAT = "iretro.analyses-view"
# 1.1 : running.step, l'étape réelle du lot ; 1.2 : running.stopping ; 1.3 : moving ; 1.4 : history[].missed, races[].can_retry ;
# 1.5 : étape plus_rapide, running.ready_at null quand la course est déjà prête
VERSION = "1.5"
DEFAULT_DURATION_MIN = 35.0    # tant qu'aucune course n'a été analysée sur ce PC
MAX_NIGHTS = 10                # nuits gardées dans l'historique
START_GRACE = timedelta(minutes=15)   # le temps laissé à l'analyse de la nuit pour démarrer avant de la dire sautée
SAMPLE_COURSES = 20            # courses mesurées pour estimer la place d'une course
DATA_ONLY_MIN = 3.0            # une course déjà filmée et montée : seules les données sont refaites
COMPRESSION_MIN = 4.0          # compression de la course entière, si elle reste à faire
FASTEST_MIN = 14.0             # le tour du plus rapide : rouvrir le replay, le filmer sous trois angles et le mien, lire les films
# Part de chaque étape du lot dans une analyse complète (batch_state.PROGRESS_STEPS), pour que la barre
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


def write_settings(root: Path, settings: dict, now: datetime | None = None) -> dict:
    """Enregistre les réglages. `since` : depuis quand cette heure-là est programmée ; il ne bouge pas
    quand seul « Éteindre le PC à la fin » change."""
    old = read_settings(root)
    same = all(old[k] == settings[k] for k in ("nightly", "time"))
    since = scheduled_since(root) if same else None
    since = since or (now or datetime.now())
    ANALYSIS_SETTINGS.write(root / "lot", {**settings, "since": since.isoformat(timespec="seconds")})
    return read_settings(root)


def restart_schedule(root: Path, now: datetime | None = None) -> None:
    """L'historique repart de zéro (« Supprimer toutes les données ») : les nuits d'avant ne comptent plus."""
    if ANALYSIS_SETTINGS.path(root / "lot").exists():
        ANALYSIS_SETTINGS.write(root / "lot", {**read_settings(root), "since": (now or datetime.now()).isoformat(timespec="seconds")})


def scheduled_since(root: Path) -> datetime | None:
    """Depuis quand l'analyse de chaque nuit est programmée à cette heure ; à défaut (réglages d'avant
    la 1.1), la date du fichier, écrit à chaque réglage."""
    try:
        doc = ANALYSIS_SETTINGS.read(root / "lot") or {}
        if isinstance(doc.get("since"), str):
            return datetime.fromisoformat(doc["since"])
        return datetime.fromtimestamp(ANALYSIS_SETTINGS.path(root / "lot").stat().st_mtime)
    except (OSError, ValueError):
        return None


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
    if (folder / "moments.json").exists() and is_filmed(folder):
        return timedelta(minutes=DATA_ONLY_MIN + (COMPRESSION_MIN if needs_compression(folder) else 0))
    return typical


def next_run(now: datetime, at: str) -> datetime:
    """Prochain passage de l'analyse de chaque nuit à l'heure `at` (« HH:MM »)."""
    hour, minute = int(at[:2]), int(at[3:])
    run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return run if run > now else run + timedelta(days=1)


def night_of(moment: datetime) -> str:
    """La nuit d'un instant : avant midi, c'est encore la nuit commencée la veille."""
    return (moment - timedelta(hours=12)).date().isoformat()


def missed_nights(now: datetime, at: str, since: datetime, runs: list[tuple[datetime, datetime]],
                  waiting: Callable[[datetime], bool]) -> list[str]:
    """Les nuits où l'analyse prévue à `at` n'a pas démarré alors qu'une course attendait : le PC était
    éteint ou en veille, et la tâche ne se rattrape pas (voir planification.task_xml). Une nuit sans
    course en attente n'a rien manqué. Une analyse lancée à la main avant midi rattrape la nuit."""
    missed = []
    run = next_run(now, at) - timedelta(days=1)
    for _ in range(MAX_NIGHTS):
        if run < since:
            break
        night = night_of(run)
        end = datetime.fromisoformat(night) + timedelta(hours=36)     # midi, le lendemain
        done = any(start < end and last >= run for start, last in runs)
        if now - run >= START_GRACE and not done and waiting(run):
            missed.append(night)
        run -= timedelta(days=1)
    return missed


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
    steps = list(batch_state.PROGRESS_STEPS)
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


def filming_fastest(entry: dict) -> bool:
    """Le tour du plus rapide de cette course se filme, une fois toutes celles du lot faites : elle est déjà prête."""
    return entry.get("statut") == batch_state.DONE and (entry.get("progress") or {}).get("current") == batch_state.FASTEST_STEP


def failure_reason(entry: dict) -> str:
    """Pourquoi une analyse a échoué, en un mot que l'appli sait dire (la première étape en échec)."""
    steps = entry.get("etapes", {})
    for step, reason in (("archive", "copy"), ("retro", "filming"), ("course", "filming"), ("compression", "compression"),
                         ("extraction", "data"), ("analyse", "data"), ("comparaison", "data"),
                         ("telemetrie", "data"), ("tour", "data"), ("evenements", "data")):
        if steps.get(step) == batch_state.FAILED:
            return reason
    return "unknown"


def course_capacity(root: Path, free_gb: float) -> int | None:
    """Combien de courses tiennent encore sur le disque, d'après la taille des dernières analysées."""
    courses = root / "courses"
    if not courses.is_dir():
        return None
    folders = sorted((d for d in courses.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True)[:SAMPLE_COURSES]
    # le verdict d'iRacing, gardé seul après « Supprimer toutes les données », n'est pas une course analysée
    sizes = [sum(f.stat().st_size for f in d.rglob("*") if f.is_file() and f.name != IRACING_LAPS.filename) for d in folders]
    sizes = [s for s in sizes if s > 0]
    if not sizes:
        return None
    return int(free_gb * 1e9 // statistics.mean(sizes))


# ---------------------------------------------------------------- la vue
def build(root: Path, now: datetime | None = None, *, replays: list[tuple[str, float]] | None = None,
          free_bytes: int | None = None, can_run: bool = False, moving: bool = False,
          measure_disk: bool = True) -> dict:
    """La vue complète. `replays` : (nom du fichier, date de modification) des replays d'iRacing.
    `moving` : le dossier des données se déplace ; le verrou est alors le sien, pas celui d'une analyse.
    `measure_disk` : faux pour ne pas mesurer la taille des courses (`iretro.background_view`, demandée souvent)."""
    root = Path(root)
    now = now or datetime.now()
    state = batch_state.load_state(root / "lot")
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
    # celle que le lot marque « en_cours », puis celle dont il filme le plus rapide ; avant qu'il y arrive
    # (il démarre, il attend qu'iRacing soit fermé), c'est la première de son verrou.
    lock = None if moving else batch_state.read_lock(root / "lot")
    running = None
    current = None
    ready = False            # la course en cours est déjà prête : il ne reste que son plus rapide à filmer
    if lock is not None:
        mine = set(lock["replays"])
        active = [(n, e) for n, e in state["replays"].items() if (e.get("statut") == "en_cours" or filming_fastest(e)) and e.get("dernier_essai")
                  and (not mine or n in mine)]
        if active:
            current = max(active, key=lambda ne: ne[1]["dernier_essai"])
        elif lock["started"] and not any(str(state["replays"].get(n, {}).get("dernier_essai") or "") >= lock["started"]
                                         for n in lock["replays"]) and lock["replays"]:
            # Le lot n'a encore commencé aucune course : c'est la première qui démarre. (Plus tard, entre
            # deux courses ou après un arrêt faute de place, on ne devine pas : la barre reste sans nom.)
            current = (lock["replays"][0], {})
        lock_time = datetime.fromisoformat(lock["started"]) if lock["started"] else now
        ready = current is not None and filming_fastest(current[1])
        if ready:
            started, own = datetime.fromisoformat(current[1]["progress"]["current_since"]), timedelta(minutes=FASTEST_MIN)
        else:
            started = datetime.fromisoformat(current[1]["dernier_essai"]) if current and current[1].get("dernier_essai") else lock_time
            own = duration_of(root, current[0], duration) if current else duration
        base = max(started + own, now + timedelta(minutes=1))
        elapsed = (now - started) / own
        track, date = label(current[0]) if current else (None, None)
        value, step = round(min(0.95, max(0.02, elapsed)), 2), None
        real = step_progress(current[1].get("progress"), now, own) if current and current[1].get("statut") == "en_cours" else None
        if real is not None:
            value, step = round(max(0.01, real[0]), 2), real[1]
        elif ready:
            step = {"id": batch_state.FASTEST_STEP, "index": 1, "count": 1}      # sa barre est à elle
        running = {"id": Path(current[0]).stem if current else None, "track": track,
                   "date": date or (stamp_iso(current[0]) if current else None),
                   "progress": value, "step": step, "ready_at": None if ready else base.isoformat(timespec="seconds"),
                   "stopping": batch_state.stop_file(root / "lot").exists()}

    # Ce qui attend : ce que le lot de cette nuit prendrait, du plus ancien au plus récent.
    picked = batch_state.select(list(replays or []), state, batch_state.since(state, now.timestamp()))
    pending = [n for n in picked if not (current and n == current[0])]
    scheduled = next_run(now, settings["time"]) if settings["nightly"] else None
    if not running:
        base = scheduled or now
    elif ready and scheduled:            # ce lot a passé toutes ses courses : ce qui attend est pour le prochain
        base = max(base, scheduled)
    queue = []
    for name in pending:
        track, date = label(name)
        base += duration_of(root, name, duration)
        queue.append({"id": Path(name).stem, "file": name, "track": track,
                      "date": date or stamp_iso(name),
                      "ready_at": base.isoformat(timespec="seconds")})
    waiting = len(queue) + (1 if running and not ready else 0)
    auto_ready = base if scheduled and waiting else None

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
            race["will_retry"] = batch_state.will_retry(e)
            race["can_retry"] = name in stamps and e["statut"] == batch_state.ABANDONED   # sinon elle est dans la file
        nights.setdefault(night_of(datetime.fromisoformat(e["dernier_essai"])), []).append(race)
    missed = set()
    since = scheduled_since(root) if settings["nightly"] else None
    runs = batch_state.runs(root / "lot")
    if since is not None:
        def waiting_at(run: datetime) -> bool:
            """Une course, déjà courue, attendait à cette heure. Seul son dernier essai est connu : s'il
            est d'après, elle n'attendait à coup sûr que si aucun lot n'avait tourné depuis la course
            (sinon elle a pu être finie ou abandonnée avant, puis relancée à la main)."""
            for name, mtime in stamps.items():
                if mtime > run.timestamp():
                    continue
                last_try = str(state["replays"].get(name, {}).get("dernier_essai") or "")
                if last_try <= run.isoformat():
                    if name in picked:
                        return True
                elif not any(mtime <= start.timestamp() < run.timestamp() for start, _ in runs):
                    return True
            return False
        missed = set(missed_nights(now, settings["time"], since, runs, waiting_at))
    for night in missed:
        nights.setdefault(night, [])
    history = [{"night": n, "missed": n in missed, "races": sorted(r, key=lambda x: str(x["date"]))} for n, r in sorted(nights.items(), reverse=True)[:MAX_NIGHTS]]

    free_gb = round(free / 1e9, 1)
    return {"format": FORMAT, "version": VERSION, "generated_at": now.isoformat(timespec="seconds"), "can_run": can_run and not moving,
            "moving": moving,
            "disk": {"free_gb": free_gb, "races_left": course_capacity(root, free_gb) if measure_disk else None},
            "running": running, "queue": queue,
            "auto": {**settings, "next_run": scheduled.isoformat(timespec="seconds") if scheduled else None,
                     "ready_at": auto_ready.isoformat(timespec="seconds") if auto_ready else None},
            "history": history}
