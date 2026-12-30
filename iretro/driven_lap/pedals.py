"""Ce que le pilote fait de ses pédales et de sa boîte tout au long du tour : quatre phases qui se suivent sans trou, et
le rapport engagé.

- `braking` et `trail_braking` : les freinages que `telemetrie.techniques` a trouvés. Le trail braking commence où le pilote
  tourne en relâchant le frein ; tout autre freinage est `braking`.
- entre deux freinages, `throttle` quand il appuie sur l'accélérateur ou le tient, `off_throttle` dès qu'il le relâche,
  même en partie, jusqu'à ce qu'il appuie de nouveau. Il faut `throttle_drop` (15 points) pour changer de l'un à l'autre, le
  même seuil que l'hésitation des techniques : en deçà, le pied tremble.
"""
from __future__ import annotations

from itertools import groupby

from ..formats.telemetrie import BRAKE, TECHNIQUES
from ..telemetrie.signals import Settings

THROTTLE, OFF_THROTTLE, BRAKING, TRAIL_BRAKING = "throttle", "off_throttle", "braking", "trail_braking"
PHASES = (THROTTLE, OFF_THROTTLE, BRAKING, TRAIL_BRAKING)
START_OF_MOVE = 0.02    # une pédale quitte sa position : 2 points, un peu plus que le bruit du capteur
MIN_S = 0.10            # une phase plus brève se fond dans celle d'avant : coup d'accélérateur en rétrogradant, pédales croisées


def _throttle_states(throttle: list[float], drop: float, full: float, off: float) -> list[str]:
    """À chaque instant, le pilote appuie (ou tient), ou relâche. Le changement est daté du début du geste, pas du moment où
    il a parcouru `drop`."""
    out = [""] * len(throttle)
    pressing = throttle[0] >= off
    start, extreme, turn = 0, throttle[0], 0        # turn : dernier instant près de l'extrême, où commence le geste suivant
    for i, x in enumerate(throttle):
        away = extreme - x if pressing else x - extreme
        if away <= START_OF_MOVE:
            turn = i
            extreme = max(extreme, x) if pressing else min(extreme, x)
        reached = x < off if pressing else x >= full        # tout en bas ou tout en haut, le geste est fini quel que soit son chemin
        if away >= drop or (reached and away > START_OF_MOVE):
            out[start:turn + 1] = [THROTTLE if pressing else OFF_THROTTLE] * (turn + 1 - start)
            pressing, start, extreme, turn = not pressing, turn + 1, x, i
    out[start:] = [THROTTLE if pressing else OFF_THROTTLE] * (len(throttle) - start)
    return out


def _merged(states: list, t: list[float], min_s: float) -> list[tuple[object, int, int]]:
    """(état, premier instant, dernier instant), sans ceux qui durent moins de `min_s`."""
    spans: list[list] = []
    i = 0
    for state, run in groupby(states):
        j = i + len(list(run))
        end = t[j] if j < len(t) else t[-1]
        if spans and (spans[-1][0] == state or end - t[i] < min_s):
            spans[-1][2] = j - 1
        else:
            spans.append([state, i, j - 1])
        i = j
    if len(spans) > 1 and t[spans[1][1]] - t[0] < min_s:        # le premier n'a personne avant lui
        spans[1][1] = 0
        del spans[0]
    return [tuple(s) for s in spans]


def phases(t: list[float], throttle: list[float | None] | None, techniques: list[dict], cfg: Settings | None = None) -> list[tuple[str | None, int, int]]:
    """Les phases du tour : (phase, premier instant, dernier instant), qui se touchent. `techniques` : celles de ce pilote,
    dans le temps de `t`. `None` là où l'accélérateur n'est pas connu."""
    cfg = cfg or Settings()
    states: list[str | None] = [None] * len(t)
    i = 0
    for known, run in groupby(throttle or [None] * len(t), key=lambda x: x is not None):
        part = list(run)
        if known:
            states[i:i + len(part)] = _throttle_states(part, cfg.throttle_drop, cfg.full, cfg.off)
        i += len(part)
    for m in techniques:
        if TECHNIQUES[m["kind"]][0] == BRAKE:
            kind = TRAIL_BRAKING if m["kind"] == TRAIL_BRAKING else BRAKING
            states = [kind if m["start_s"] <= x < m["end_s"] else s for s, x in zip(states, t)]
    return _merged(states, t, MIN_S)


def gears(t: list[float], gear: list[int | None]) -> list[tuple[int, int, int]]:
    """Les rapports engagés : (rapport, premier instant, dernier instant). Le point mort d'un changement de rapport compte
    avec le rapport d'avant : celui qui suit est engagé quand il se lit."""
    held, last = [], next((g for g in gear if g), None)
    for g in gear:
        last = g or last
        held.append(last)
    return [] if last is None else _merged(held, t, MIN_S)
