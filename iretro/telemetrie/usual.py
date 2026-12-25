"""Mes gestes habituels dans chaque virage : où, d'habitude, je passe du freinage en ligne au trail braking, je lâche
le frein, je reprends l'accélérateur, je suis à fond.

Rien n'est détecté ici : ces repères viennent des techniques datées (techniques.py), passage propre par passage propre,
et chacun est la médiane de mes passages. Un geste que je ne fais pas dans la plupart d'entre eux n'est pas une
habitude : il vaut null.

Toutes les distances sont en **mètres avant le point le plus lent** du virage, comme le `brake_m` de reference_gap.json ;
négatives, elles sont après lui.
"""
from __future__ import annotations

import bisect
import statistics

from ..values import rounded

MIN_PASSES = 2          # en deçà, pas d'habitude (la même règle que les temps par virage)
MIN_SHARE = 0.5         # part de mes passages où le geste est là
TOUCHING_S = 0.1        # deux gestes de frein plus proches n'en font qu'un : freinage en ligne, puis trail braking
MAIN_BRAKES = ("straight_braking", "trail_braking", "corner_braking")
PICK_UPS = ("clean_throttle", "hesitant_throttle")
MARKS = ("brake_m", "turn_in_m", "release_m", "throttle_m", "first_drop_m", "full_throttle_m")


def _braking(moments: list[dict], slowest_s: float) -> list[dict] | None:
    """Le freinage du virage : le plus long de ceux commencés avant le point le plus lent."""
    groups: list[list[dict]] = []
    for m in moments:
        if m["kind"] not in MAIN_BRAKES or m["start_s"] >= slowest_s:
            continue
        if groups and m["start_s"] - groups[-1][-1]["end_s"] <= TOUCHING_S:
            groups[-1].append(m)
        else:
            groups.append([m])
    return max(groups, key=lambda g: g[-1]["end_s"] - g[0]["start_s"]) if groups else None


def _instants(moments: list[dict], slowest_s: float) -> dict[str, float | None]:
    """Les instants d'un passage, `None` pour un geste absent."""
    out: dict[str, float | None] = dict.fromkeys(MARKS)
    braking = _braking(moments, slowest_s)
    if not braking:
        return out
    trail = next((m for m in braking if m["kind"] == "trail_braking"), None)
    out["brake_m"] = braking[0]["start_s"]
    out["turn_in_m"] = trail["start_s"] if trail else None
    out["release_m"] = released = braking[-1]["end_s"]
    again = next((m["start_s"] for m in moments if m["kind"] in MAIN_BRAKES and m["start_s"] > released), float("inf"))
    ups = [m for m in moments if m["kind"] in PICK_UPS and released <= m["start_s"] < again]
    if ups:
        out["throttle_m"] = ups[0]["start_s"]
        out["first_drop_m"] = next((m["measures"]["first_drop_s"] for m in ups if m["measures"].get("first_drop_s") is not None), None)
        out["full_throttle_m"] = next((m["end_s"] for m in ups if m["measures"].get("full")), None)
    return out


def _after_previous(pct: list, i: int, previous: float | None, apex: float) -> int:
    """Premier échantillon après le point le plus lent du virage d'avant : un freinage commencé avant l'entrée du virage
    (pour le premier du tour, avant la ligne) est bien le sien. `i` : l'entrée du virage."""
    if previous is None or previous == apex:
        return i
    room = (apex - previous) % 1.0
    while i > 0 and pct[i - 1] is not None and (apex - pct[i - 1]) % 1.0 < room:
        i -= 1
    return i


def usual(techniques: list[dict], passes: list[dict], corners: list[dict], ch: dict, length_m: float) -> dict[str, dict | None]:
    """Mes repères habituels par virage ; `None` pour un virage sans assez de passages propres, ou sans vrai freinage."""
    t, pct = ch["t"], ch["lap_pct"]
    out: dict[str, dict | None] = {}
    previous = {c["id"]: corners[i - 1].get("apex_pct") for i, c in enumerate(corners)}
    for c in corners:
        out[c["id"]] = None
        clean = [p for p in passes if p["corner"] == c["id"] and p.get("clean") and p.get("time_s")]
        if c.get("apex_pct") is None or len(clean) < MIN_PASSES:
            continue

        def before(at_s: float | None, apex: float = c["apex_pct"]) -> float | None:
            """Mètres avant le point le plus lent, au plus près (un virage peut enjamber la ligne)."""
            i = min(bisect.bisect_left(t, at_s), len(t) - 1) if at_s is not None else None
            return None if i is None or pct[i] is None else ((apex - pct[i] + 0.5) % 1.0 - 0.5) * length_m

        seen: dict[str, list[float]] = {k: [] for k in MARKS}
        for p in clean:
            i, j = bisect.bisect_left(t, p["start_s"]), bisect.bisect_right(t, p["end_s"])
            from_s = t[_after_previous(pct, i, previous[c["id"]], c["apex_pct"])] if i < len(t) else p["start_s"]
            mine = [m for m in techniques if from_s <= m["start_s"] < p["end_s"]]
            slowest_s = next((t[k] for k in range(i, j) if (m := before(t[k])) is not None and m <= 0), None)
            if slowest_s is None:
                continue
            for k, at_s in _instants(mine, slowest_s).items():
                if (m := before(at_s)) is not None:
                    seen[k].append(m)
        marks = {k: rounded(statistics.median(v), 1) if len(v) >= max(MIN_PASSES, MIN_SHARE * len(clean)) else None for k, v in seen.items()}
        # chaque repère a sa médiane, prise sur les passages où il existe : un relâchement hors de la reprise n'aurait pas de sens
        throttle, drop, full = marks["throttle_m"], marks["first_drop_m"], marks["full_throttle_m"]
        if drop is not None and (throttle is None or drop > throttle or (full is not None and drop < full)):
            marks["first_drop_m"] = None
        if marks["release_m"] is not None:
            out[c["id"]] = {"passes": len(clean), **marks}
    return out
