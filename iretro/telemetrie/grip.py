"""Le budget d'adhérence : la part de ce que la piste et la voiture permettaient que j'ai vraiment utilisée.

Freiner et tourner se partagent la même adhérence. Rien n'est calculé d'après un modèle de pneu : à chaque endroit du
circuit, la référence est la plus grande force que j'ai atteinte là, dans cette course (`best_g`). Elle contient déjà le
relief, le dévers, la gomme et la voiture du jour. Un passage se lit donc toujours contre les autres passages au même endroit.

Du début de mon freinage au point le plus lent seulement : ensuite, c'est souvent le moteur qui limite, pas le pneu.

Limites : la référence est mon meilleur, pas la limite du pneu ; et tout utiliser ne prouve pas que je vais vite.
Bibliothèque standard seulement.
"""
from __future__ import annotations

import bisect
import math

from ..values import rounded
from .signals import smooth

STEP_M = 5.0
SMOOTH_S = 0.25             # vibreurs et bosses ne sont pas de l'adhérence
LIMIT_SHARE = 0.50          # endroit où l'adhérence compte : la référence y vaut au moins la moitié de mon maximum
MIN_PASSES = 3              # moins de passages propres : pas de référence


def _lap_force(ch: dict, force: list[float], length_m: float, start_s: float, end_s: float, n: int) -> list[float | None]:
    """La force du tour, tous les STEP_M mètres."""
    a, b = bisect.bisect_left(ch["t"], start_s), bisect.bisect_right(ch["t"], end_s)
    out: list[float | None] = [None] * n
    for i in range(a, b):
        p = ch["lap_pct"][i]
        if p is not None:
            k = min(n - 1, int(p * length_m / STEP_M))
            out[k] = max(out[k] or 0.0, force[i])
    for k in range(1, n):           # à plus de 300 km/h, une mesure tous les 1,4 m : un pas vide est un trou de la télémétrie
        if out[k] is None:
            out[k] = out[k - 1]
    return out


def budget(ch: dict, length_m: float, laps: list[dict], passes: list[dict]) -> dict | None:
    """Ajoute `grip` à chaque passage et rend la référence du circuit ; None sans les voies ou sans assez de passages propres."""
    if not ch.get("lat_accel_g") or not ch.get("long_accel_g") or not ch.get("lap_pct"):
        return None
    step = (ch["t"][-1] - ch["t"][0]) / max(1, len(ch["t"]) - 1)
    half = max(0, round(SMOOTH_S / max(step, 1e-3) / 2))
    lat, lon = (smooth([x or 0.0 for x in ch[name]], half) for name in ("lat_accel_g", "long_accel_g"))
    force = [math.hypot(x, y) for x, y in zip(lat, lon)]
    n = max(1, math.ceil(length_m / STEP_M))
    by_lap = {lp["n"]: _lap_force(ch, force, length_m, lp["debut_s"], lp["fin_s"], n) for lp in laps}
    best: list[float | None] = [None] * n
    seen = [0] * n
    clean = [p for p in passes if p.get("clean") and p.get("time_s") and p["lap"] in by_lap]
    spans = {}
    for p in clean:
        a, middle, b = (_place(ch, t, length_m) for t in (p["start_s"], (p["start_s"] + p["end_s"]) / 2, p["end_s"]))
        if a is None or middle is None or b is None:
            continue
        # le virage touche la ligne : sa première ou sa dernière mesure est déjà de l'autre côté
        a, b = 0 if a > middle else a, n - 1 if b < middle else b
        spans[p["id"]] = (a, b)
        for k in range(a, b + 1):
            x = by_lap[p["lap"]][k]
            if x is not None:
                best[k], seen[k] = max(best[k] or 0.0, x), seen[k] + 1
    known = [x for x, c in zip(best, seen) if x is not None and c >= MIN_PASSES]
    if not known:
        return None
    best = [x if c >= MIN_PASSES else None for x, c in zip(best, seen)]
    floor = LIMIT_SHARE * max(known)
    for p in clean:
        if p["id"] not in spans or p.get("min_speed_m") is None:
            continue
        # depuis le début de mon freinage : freiner plus tard que mes autres tours n'est pas de l'adhérence perdue
        first = (p.get("braking") or {}).get("start_m")
        a = max(spans[p["id"]][0], int(first / STEP_M) + 1 if first is not None else 0)
        slow = min(n - 1, int(p["min_speed_m"] / STEP_M))
        shares = [(by_lap[p["lap"]][k] / best[k], k) for k in range(a, slow + 1)
                  if best[k] is not None and best[k] >= floor and by_lap[p["lap"]][k] is not None]
        if len(shares) < 3:
            continue
        low, where = min(shares)
        p["grip"] = {"used_pct": rounded(100 * sum(x for x, _ in shares) / len(shares), 1),
                     "lowest_pct": rounded(100 * low, 1), "lowest_m": rounded((where + 0.5) * STEP_M, 1)}
    return {"step_m": STEP_M, "best_g": [rounded(x, 2) for x in best]}


def _place(ch: dict, t: float, length_m: float) -> int | None:
    i = min(len(ch["t"]) - 1, bisect.bisect_left(ch["t"], t))
    p = ch["lap_pct"][i]
    return None if p is None else min(math.ceil(length_m / STEP_M) - 1, int(p * length_m / STEP_M))
