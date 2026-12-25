"""Le rythme d'un adversaire avant une bataille : combien l'écart fond à chaque tour.

Quentin, 19/12 : « il reprend 0,5 s par tour depuis 5 tours ». Mesuré sur la ligne, où l'écart au chrono est
la différence des temps de passage : une fois la bataille engagée, les deux voitures roulent au même rythme,
c'est l'approche qui raconte quelque chose."""
from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

from ..trace import Trace

MIN_LAPS = 2        # un seul tour plus rapide n'est pas un rythme
MIN_S = 0.2         # par tour, en moyenne : en dessous, l'écart ne bouge pas vraiment
MIN_LAP_S = 0.1     # à chaque tour : un tour où l'écart stagne arrête le compte
MAX_S = 3.0         # un tour qui change l'écart de plus que ça : une faute ou un arrêt, pas un rythme


def closing_pace(trace: Trace, opponent: int, before_s: float, breaks: Sequence[tuple[float, float]] = ()) -> dict | None:
    """L'approche qui mène à une action commencée à `before_s` : `{"s_per_lap", "laps"}`, ou None.

    `s_per_lap` est mon temps au tour face au sien, comme partout dans l'appli : positif (rouge), il est plus
    rapide et me rattrape ; négatif (vert), je le rattrape. Les tours comptés sont les derniers, à la suite, où
    l'écart fond, la même voiture restant devant. `breaks` : mes fautes, de l'instant à
    mon retour au rythme ; un tour qu'elles touchent ne dit rien du rythme."""
    lines: list[tuple[float, float]] = []   # (mon passage sur la ligne, son écart : positif s'il est derrière)
    lap = 1
    while True:
        mine, his = trace.time_at_dist(trace.player, float(lap)), trace.time_at_dist(opponent, float(lap))
        if mine is None or his is None or max(mine, his) > before_s:
            break
        lines.append((mine, his - mine))
        lap += 1
    closed: list[float] = []
    for (t0, a), (t1, b) in reversed(list(pairwise(lines))):
        change = abs(a) - abs(b)
        if a * b <= 0 or not MIN_LAP_S <= change <= MAX_S or any(begin <= t1 and end > t0 for begin, end in breaks):
            break
        closed.append(change)
    if len(closed) < MIN_LAPS or sum(closed) / len(closed) < MIN_S:
        return None
    pace = sum(closed) / len(closed)
    return {"s_per_lap": round(pace if lines[-1][1] > 0 else -pace, 2), "laps": len(closed)}
