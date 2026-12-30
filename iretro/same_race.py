"""Une même course gardée dans deux fichiers de replay : la reconnaître, pour ne la filmer et ne la compter qu'une fois.

Soit le replay a été enregistré deux fois (en sortant de la voiture, puis en quittant la session) : l'un des deux
fichiers n'apprend rien de plus sur ma course. Soit j'ai rejoint la course après une coupure : chaque fichier n'en
montre qu'une partie, et les deux se gardent. iRacing numérote chaque session (`SubSessionID`) et je n'y ai qu'une
voiture : cela suffit à reconnaître la course, quel que soit le nom des fichiers.

Lu par la capture (`retro`), une fois le replay parcouru et avant de filmer, et par le bilan de la semaine. Ne lit
que les fichiers d'une course, par `iretro.formats`.
"""
from __future__ import annotations

from collections.abc import Hashable
from pathlib import Path

from . import compat
from .formats import COURSE, FULL_RACE, TRACE, is_filmed, remove_file, replace_file
from .trace import Trace

EDGE_S = 3.0             # une vidéo commence jusqu'à 1,8 s après le début du replay et finit jusqu'à 0,9 s trop tôt (15 courses)
STOPPED_LAPS = 0.002     # ma voiture est arrêtée si elle n'avance pas de plus que ça (8 m sur un tour de 4 km)


class AlreadyFilmed(Exception):
    """La course de ce replay est déjà filmée, depuis un autre fichier."""


def race_key(course: dict) -> Hashable | None:
    """Ce qui désigne ma course d'un course.json : la session iRacing, la course dans cette session, ma voiture. None
    sans numéro de session (hors ligne) : rien ne permet de la reconnaître."""
    subsession = compat.to_int(compat.get(course, "session", "subsession_id"))
    if not subsession:
        return None
    return subsession, compat.get(course, "session", "num_session_course"), compat.get(course, "pilote", "car_idx")


def check(folder: Path, trace: Trace, end_s: float | None, say=print) -> None:
    """Avant de filmer le replay rangé dans `folder` : lève AlreadyFilmed si la vidéo d'une autre course montre déjà
    tout ce qu'il montre de la mienne, qui finit à `end_s` (`course_entiere.fin_de_course`)."""
    if COURSE.path(folder).exists():     # déjà analysée, avec sa page dans l'appli : elle la garde
        return
    mine = (trace.subsession_id, trace.session_num, trace.player)
    for other in sorted(path.parent for path in folder.parent.glob(f"*/{COURSE.filename}")):
        course = COURSE.read(other) or {}
        if race_key(course) != mine:
            continue
        begin, finish = _film(other)
        if begin is None or finish is None or begin > trace.t[0] + EDGE_S or finish < _my_end(trace, end_s) - EDGE_S:
            say(f"Même course que {other.name}, qui n'en montre pas tout : celle-ci est filmée aussi.")
            continue
        _keep_longest_reading(folder, trace, other, begin, compat.to_float(compat.get(course, "chrono", "fin_trace_s")))
        raise AlreadyFilmed(f"même course que {other.name}, déjà filmée")


def _film(folder: Path) -> tuple[float | None, float | None]:
    """Du début à la fin de la vidéo de cette course, en temps de session ; None si elle n'est pas filmée ou pas datée."""
    segments = (FULL_RACE.read(folder) or {}).get("segments") if is_filmed(folder) else None
    return (segments[0].get("debut_s"), segments[-1].get("fin_s")) if segments else (None, None)


def _my_end(trace: Trace, end_s: float | None) -> float:
    """Dernier instant de ma course à voir dans ce replay : sa fin, ou dès que ma voiture ne bouge plus. Arrêtée hors
    piste, elle y reste jusqu'au bout du replay : un enregistrement fait un peu plus tard n'en montre pas plus."""
    seen = [(t, d) for t, d in zip(trace.t, trace.dist[trace.player]) if d is not None]
    stopped_s = next((t for t, d in reversed(seen) if abs(d - seen[-1][1]) > STOPPED_LAPS), seen[0][0])
    return stopped_s if end_s is None else min(end_s, stopped_s)


def _keep_longest_reading(folder: Path, trace: Trace, other: Path, begin_s: float, other_end_s: float | None) -> None:
    """Des deux relevés de la même course (`trace.jsonl.gz`), le plus long reste, dans le dossier de celle qui est
    filmée : quand je pars avant les autres, le replay enregistré en dernier a leur arrivée et les résultats définitifs.
    course.json est alors refait par le lot (`lot.steps.rattraper_extractions`), plus ancien que ce relevé daté de maintenant."""
    if other_end_s is not None and trace.t[0] <= begin_s + EDGE_S and trace.t[-1] > other_end_s + EDGE_S:
        replace_file(TRACE.path(folder), TRACE.path(other))
        TRACE.path(other).touch()
    else:
        remove_file(TRACE.path(folder))
