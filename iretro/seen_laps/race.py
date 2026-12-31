"""Quels tours lire dans une course, lequel des miens leur sert de référence, et où ils sont dans le replay."""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from .. import common
from ..formats import COURSE, SEEN_LAPS, TELEMETRY, TRACE, read_raw, remove_file, time_jumps
from ..launch_replay import replay_dir
from ..other_driver.recording import RATE
from ..telemetrie import extraction
from ..telemetrie.ibt import Ibt
from ..trace import find_time_jumps
from ..weather import is_wet
from .knowledge import dry

AROUND_S = 5.0              # la trace n'a que quelques images par seconde de course


class NothingToRead(RuntimeError):
    """La course n'a pas de tour à lire, ou aucun des miens pour servir de référence."""


@dataclass(frozen=True)
class Lap:
    """Un tour : la voiture, ce que course.json en dit, et ses images dans le replay."""
    car: int
    me: bool
    lap: dict
    first: int
    last: int


@dataclass(frozen=True)
class Mine:
    """Un de mes tours, avec le replay où le filmer et mon enregistrement qui dit où j'y étais."""
    replay: str
    lap: Lap
    recording: Path
    session: int | None         # le numéro de la course dans cet enregistrement


def me(course: dict) -> int | None:
    return (course.get("pilote") or {}).get("car_idx")


def _seconds(lap: dict) -> float | None:
    return lap.get("temps_officiel_s") or lap.get("temps_s")


def _froze(lap: dict, jumps: list[dict]) -> bool:
    """Le jeu s'est figé pendant ce tour : le replay n'en a pas tout."""
    return any(j["from_s"] < lap["fin_s"] and lap["debut_s"] < j["to_s"] for j in jumps)


def clean_laps(course: dict, car: int | None) -> list[dict]:
    """Les tours propres et chronométrés d'une voiture que le replay a en entier, du plus rapide au plus lent."""
    laps = next((v.get("tours") for v in course.get("voitures") or [] if v["car_idx"] == car), None) or []
    return sorted((lap for lap in laps if lap.get("propre") and _seconds(lap) and not _froze(lap, time_jumps(course))), key=_seconds)


def fastest(course: dict) -> tuple[int, dict] | None:
    """(voiture, tour) du plus rapide de la course, sur la même voiture que moi ; None si c'est moi."""
    mine = next((v for v in course.get("voitures") or [] if v["car_idx"] == me(course)), {})
    best = [(v["car_idx"], laps[0]) for v in course.get("voitures") or []
            if v.get("voiture_id") == mine.get("voiture_id") and (laps := clean_laps(course, v["car_idx"]))]
    quickest = min(best, key=lambda x: _seconds(x[1]), default=None)
    return quickest if quickest and quickest[0] != mine.get("car_idx") else None


def found(folder: Path, course: dict, car: int, lap: dict) -> Lap:
    """Ce tour dans le replay, d'après la trace : elle note l'heure de session et le numéro de chaque image relevée."""
    header, rows, _ = read_raw(TRACE.path(folder))
    race = header.get("race_session_num")
    seen = np.array([(r["SessionTime"], r["ReplayFrameNum"]) for r in rows if race is None or r.get("SessionNum") == race], float).reshape(-1, 2)
    during = (seen[:, 0] >= lap["debut_s"] - AROUND_S) & (seen[:, 0] <= lap["fin_s"] + AROUND_S)
    if not during.any():
        raise NothingToRead(f"le tour {lap['n']} n'est pas dans la trace de {folder.name}")
    if _froze(lap, find_time_jumps(*seen.T.tolist())):      # course.json peut dater d'avant qu'on relève ces trous
        raise NothingToRead(f"le jeu s'est figé pendant le tour {lap['n']} : le replay n'en a pas tout")
    start = float(np.median(seen[during, 1] - seen[during, 0] * RATE))
    return Lap(car, car == me(course), lap, *(round(lap[k] * RATE + start) for k in ("debut_s", "fin_s")))


def video_name(car: int | str, number: int | str) -> str:
    return f"seen_lap-{car}-{number}.mp4"


def videos(folder: Path) -> dict[tuple[int, int], dict]:
    """La vidéo des tours déjà écrits dans seen_laps.json, tant que son fichier est là : (voiture, tour) -> vidéo."""
    laps = (SEEN_LAPS.read(folder) or {}).get("laps") or []
    return {(lap["car_idx"], lap["lap"]): lap["video"] for lap in laps if lap["video"] and (common.DATA_DIR / lap["video"]["path"]).is_file()}


def is_up_to_date(folder: Path) -> bool:
    """Le plus rapide de cette course est déjà lu, et sa vidéo est là."""
    quickest = fastest(COURSE.load(folder))
    return quickest is not None and (quickest[0], quickest[1]["n"]) in videos(folder)


def sweep(folder: Path) -> None:
    """Efface les vidéos sans tour dans seen_laps.json : celles d'une lecture ratée ou arrêtée net, d'un tour qui n'est plus lu. S'il est là
    mais ne se lit pas (abîmé, ou d'une version plus récente), rien ne dit lesquelles : aucune."""
    if SEEN_LAPS.path(folder).is_file() and SEEN_LAPS.read(folder) is None:
        return
    kept = {video_name(*lap) for lap in videos(folder)}
    for file in folder.glob(video_name("*", "*")):          # celle qui s'écrivait encore (.part.mp4) aussi
        if file.name not in kept:
            with suppress(OSError):                         # quelqu'un la regarde : la prochaine fois
                remove_file(file)


def was_wet(course: dict) -> bool:
    """La piste était mouillée, d'après la course ou, si elle date d'avant qu'on le mesure, d'après mes enregistrements."""
    return is_wet(course) or not all(dry(path) for path in extraction.trouver(course))


def replay(course: dict) -> str | None:
    """Le fichier du replay de cette course, s'il est encore là et n'a pas été remplacé : iRacing en ouvrirait un autre sans le dire."""
    about = course.get("replay") or {}
    file = replay_dir() / about["fichier"] if about.get("fichier") else None
    return file.name if file and file.is_file() and about.get("taille") in (None, file.stat().st_size) else None


def _during(recording: Path, session: int | None) -> tuple[float, float]:
    """De quand à quand cet enregistrement couvre la course, en heure de session : il a pu commencer aux qualifications."""
    with Ibt(recording) as ibt:
        told = ibt.voies(["SessionTime", "SessionNum"])
    t = np.array(told["SessionTime"], float)
    if session is not None and told.get("SessionNum"):
        t = t[np.array(told["SessionNum"]) == session]
    return (float(t.min()), float(t.max())) if len(t) else (0.0, 0.0)


def _mine(folder: Path, course: dict, besides: int | None) -> Mine | None:
    """Mon tour propre le plus rapide de cette course, `besides` mis à part, si son replay et mon enregistrement existent encore."""
    there, session = replay(course), (course.get("session") or {}).get("num_session_course")
    if there is None or was_wet(course):
        return None
    recorded = [(path, *_during(path, session)) for path in extraction.trouver(course)]
    for lap in clean_laps(course, me(course)):
        path = next((path for path, begins, ends in recorded if begins <= lap["debut_s"] and lap["fin_s"] <= ends), None)
        if path and lap["n"] != besides:
            return Mine(there, found(folder, course, me(course), lap), path, session)
    return None


def reference(folder: Path, course: dict, besides: int | None = None) -> Mine:
    """Le tour à moi sur lequel lire ceux de cette course : un tour de la course, sinon de la plus proche avec la même voiture sur le même
    circuit. D'une course à l'autre, la lumière et le temps changent, pas le sol. `besides` : le numéro d'un tour de cette course à ne
    pas prendre."""
    if one := _mine(folder, course, besides):
        return one
    day, others = datetime.fromisoformat(course["date"]), []
    for path in folder.resolve().parent.glob(f"*/{TELEMETRY.filename}"):
        other = COURSE.read(path.parent) if path.parent.name != folder.resolve().name else None
        if other and all((other.get(key) or {}).get("id") == (course.get(key) or {}).get("id") for key in ("circuit", "voiture")):
            others.append((abs(datetime.fromisoformat(other["date"]) - day), path.parent, other))
    for _, where, other in sorted(others, key=lambda x: x[0]):
        if one := _mine(where, other, None):
            return one
    raise NothingToRead("aucun de mes tours sur ce circuit n'a encore son replay et sa télémétrie")
