"""Mes techniques de pilotage, détectées dans la télémétrie : le moteur de détection.

Lit ensemble frein, accélérateur, volant et mouvements de la voiture (voies de telemetrie.json.gz)
et rend des **moments datés** : du frein (freinage en ligne, trail braking...), de l'accélérateur
(reprise franche ou hésitante, lever de pied, roue libre) et de l'équilibre (sous-virage, survirage,
tête-à-queue, blocage de roue). Il nomme ce que je fais ; il ne juge pas si c'est bien, et n'affiche rien : les
pages et la vidéo lisent `techniques` de pilotage.json (docs/format-telemetrie.md).

Théorie et sources : https://claude.ai/artifact/Ld2sLuw6yZ2JzzH4ovvzKi

Deux principes :
- **Le virage réel, pas le tronçon.** Un tronçon de l'analyse contient parfois plusieurs virages (un
  gauche rapide puis une épingle). Le début du virage se lit dans la force latérale.
- **La voiture sert de référence à elle-même.** L'adhérence maximale, la glisse habituelle de
  l'arrière et le volant habituel pour une courbe donnée sont mesurés sur la course : pas de réglage
  par voiture. « Sous-virage » veut donc dire « plus que d'habitude sur cette course ».

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
import math

from ..values import rounded
from .balance import balance, moment
from .car import quantile
from .signals import Settings, Signals

# types de moments, par famille (`track`) : une famille = une ligne à l'écran
BRAKE, THROTTLE, BALANCE = "brake", "throttle", "balance"

# chaque type : sa famille et son nom affiché, seule source des noms
KINDS = {
    "straight_braking": (BRAKE, "Freinage en ligne"),
    "trail_braking": (BRAKE, "Trail braking"),
    "corner_braking": (BRAKE, "Freinage en virage"),
    "light_braking": (BRAKE, "Petit freinage"),
    "clean_throttle": (THROTTLE, "Reprise franche"),
    "hesitant_throttle": (THROTTLE, "Reprise hésitante"),
    "lift": (THROTTLE, "Lever de pied"),
    "coasting": (THROTTLE, "Roue libre"),
    "understeer": (BALANCE, "Sous-virage"),
    "oversteer": (BALANCE, "Survirage"),
    "four_wheel_drift": (BALANCE, "Glisse des quatre roues"),
    "brake_release_rotation": (BALANCE, "Rotation au lâcher de frein"),
    "spin": (BALANCE, "Tête-à-queue"),
    "wheel_lock": (BALANCE, "Blocage de roue"),
    "partial_wheel_lock": (BALANCE, "Début de blocage"),
}


# ---------------------------------------------------------------- frein

def _released(s: Signals, a: int, b: int) -> bool:
    """Le frein se relâche progressivement en tournant, de a (après le pic) à b : assez longtemps, et en
    baissant nettement.
    Gardé à fond puis lâché d'un coup, c'est un freinage en virage, pas du trail braking."""
    part = s.brake[a:b + 1]
    return s.t[b] - s.t[a] >= s.cfg.trail_min_s and sum(part) / len(part) <= s.cfg.trail_release * s.brake[a]


def _turn_around(s: Signals, k: int) -> tuple[int, int, int]:
    """(début, instant le plus chargé, fin) du virage en cours en k : même côté, sans se décharger."""
    sign, share = math.copysign(1.0, s.lat[k]), s.cfg.turn_in_share

    def bounds(level):
        i = j = k
        while i > 0 and s.lat[i - 1] * sign >= level:
            i -= 1
        while j + 1 < s.n and s.lat[j + 1] * sign >= level:
            j += 1
        return i, j

    i, j = bounds(share * abs(s.lat[k]))
    peak = max(range(i, j + 1), key=lambda x: s.lat[x] * sign)
    i, j = bounds(share * abs(s.lat[peak]))
    return i, peak, j


def _turn_of(s: Signals, a: int, b: int) -> tuple[int, int, int] | None:
    """Le virage pris pendant le freinage [a, b], None s'il est fait en ligne. Par ordre : celui où le
    frein se relâche, celui pris plus tôt pendant le freinage, celui qui suit et où le frein se prolonge."""
    c = s.cfg
    if not s.lat or not s.max_lat:
        return None
    after = max(b + 1, bisect.bisect_right(s.t, s.t[b] + c.turn_after_s))
    for k in (b, max(range(a, b + 1), key=lambda i: abs(s.lat[i])), max(range(b, after), key=lambda i: abs(s.lat[i]))):
        if abs(s.lat[k]) < c.turn_min_share * s.max_lat:
            continue
        start, peak, end = _turn_around(s, k)
        together = s.t[min(end, b)] - s.t[max(start, a)]
        if together >= c.trail_min_s or (start <= a and end >= b):
            return start, peak, end
    return None


def _brake(s: Signals) -> list[dict]:
    c, out = s.cfg, []
    for a, b in s.spans(lambda i: s.valid[i] and s.brake[i] >= c.brake_on, c.brake_min_s, c.brake_gap_s):
        peak = max(range(a, b + 1), key=lambda i: s.brake[i])
        if s.brake[peak] < c.brake_min_peak:
            continue
        # le pic : la première fois qu'on atteint (à 3 points près) la pression maximale
        peak = next(i for i in range(a, b + 1) if s.brake[i] >= s.brake[peak] - 0.03)
        # frein remis : il baisse, puis remonte (chaque fois de `reapply`)
        reapplied, falling, ref = 0, False, s.brake[peak]
        for x in s.brake[peak:b + 1]:
            if falling:
                ref = min(ref, x)
                if x >= ref + c.reapply:
                    reapplied, falling, ref = reapplied + 1, False, x
            else:
                ref = max(ref, x)
                if x <= ref - c.reapply:
                    falling, ref = True, x
        decel = quantile([-s.lon[i] for i in range(a, b + 1)], 0.8) if s.lon else None
        common = {"peak_pct": rounded(100 * s.brake[peak], 1), "time_to_peak_s": rounded(s.t[peak] - s.t[a]),
                  "reapplied": reapplied, "decel_g": rounded(decel, 2),
                  "at_limit": None if decel is None or not s.max_decel else decel >= c.limit_share * s.max_decel}
        turn = _turn_of(s, a, b)
        if turn is None:
            light = s.brake[peak] < c.light_peak and s.t[b] - s.t[a] <= c.light_max_s
            out.append(moment("light_braking" if light else "straight_braking", a, b, common))
            continue
        turn_in = max(turn[0], a)
        common["brake_at_turn_in_pct"] = rounded(100 * s.brake[turn_in], 1)
        # où finit le frein par rapport au moment le plus chargé du virage (négatif : avant)
        common["release_vs_max_load_s"] = rounded(s.t[b] - s.t[turn[1]])
        if s.t[turn_in] - s.t[a] >= c.brake_min_s:
            out.append(moment("straight_braking", a, turn_in, common))
        else:
            turn_in = a         # déjà en virage au moment de freiner : tout le freinage se fait en tournant
        released = _released(s, max(turn_in, peak), b)
        out.append(moment("trail_braking" if released else "corner_braking", turn_in, b, common))
    return out


# ---------------------------------------------------------------- accélérateur

def _pick_ups(s: Signals, a: int) -> list[dict]:
    """Les reprises d'accélérateur qui suivent un freinage fini en a, jusqu'à la pleine charge. Un
    accélérateur relâché pour de bon (roue libre) termine la reprise ; la suivante recommence après."""
    c, out, i = s.cfg, [], a + 1
    pause, hold = round(c.coast_min_s / s.step), round(c.full_before_s / s.step)
    if i < s.n and s.throttle[i] >= c.full:
        return out              # frein effleuré sans lâcher l'accélérateur : rien à reprendre
    while True:
        while i < s.n and s.valid[i] and s.brake[i] < c.brake_min_peak and s.throttle[i] < c.off:
            i += 1
        if i >= s.n or not s.valid[i] or s.brake[i] >= c.brake_min_peak:
            return out
        start, high, low, drops, off, full, first = i, s.throttle[i], None, 0, 0, 0, None
        while i < s.n and s.valid[i] and s.brake[i] < c.brake_min_peak and off < pause and full < hold:
            x = s.throttle[i]
            if low is None:                             # l'accélérateur monte
                high = max(high, x)
                if x <= high - c.throttle_drop:
                    drops, low = drops + 1, x
                    first = s.t[i] if first is None else first
            else:                                       # il est redescendu : attendre qu'il remonte
                low = min(low, x)
                if x >= low + c.throttle_drop:
                    high, low = x, None
            off = off + 1 if x < c.off else 0
            full = full + 1 if x >= c.full else 0       # tenue un moment, pas seulement touchée
            i += 1
        reached = full > 0
        end = max(start, i - (full if reached else 1 + off))
        if drops or reached:
            out.append(moment("hesitant_throttle" if drops else "clean_throttle", start, end,
                               {"drops": drops, "first_drop_s": rounded(first), "full": reached}))
        if reached or off < pause:
            return out


def _throttle(s: Signals, brakes: list[dict]) -> list[dict]:
    c, out = s.cfg, []
    # une seule reprise par freinage : le freinage en ligne et le trail braking qui le suit n'en font qu'un
    ends = [x["j"] for k, x in enumerate(brakes) if k + 1 == len(brakes) or brakes[k + 1]["i"] > x["j"]]
    for j in ends:
        out += _pick_ups(s, j)
    taken = [(p["i"], p["j"]) for p in out]
    # lever de pied : depuis la pleine charge, sans frein
    i = 1
    while i < s.n:
        if not (s.valid[i] and s.throttle[i - 1] >= c.full > s.throttle[i]):
            i += 1
            continue
        j = i
        while j + 1 < s.n and s.throttle[j + 1] < c.full and s.brake[j + 1] < c.brake_on and s.valid[j + 1]:
            j += 1
        braked = j + 1 < s.n and s.brake[j + 1] >= c.brake_on
        low = min(s.throttle[i:j + 1])
        full_before = all(x >= c.full for x in s.throttle[max(0, i - round(c.full_before_s / s.step)):i])
        long = s.t[j] - s.t[i] >= (c.lift_brake_s if braked else c.lift_min_s)
        if low < c.lift_below and long and full_before and not any(a <= i <= b for a, b in taken):
            out.append(moment("lift", i, j, {"min_throttle_pct": rounded(100 * low, 1)}))
            taken.append((i, j))
        i = j + 1
    # roue libre : ni frein ni accélérateur, hors d'un lever de pied déjà nommé
    lifts = [(x["i"], x["j"]) for x in out if x["kind"] == "lift"]
    for a, b in s.spans(lambda k: s.valid[k] and s.throttle[k] < c.off and s.brake[k] < c.brake_on, c.coast_min_s):
        if not any(x <= a <= y for x, y in lifts):
            out.append(moment("coasting", a, b, {}))
    return out


# ---------------------------------------------------------------- tout ensemble

def detect(channels: dict, length_m: float, laps: list[dict], corners: list[dict],
           settings: Settings | None = None, front_weight: float | None = None, reference: dict | None = None) -> list[dict]:
    """Mes techniques sur la course, dans l'ordre du temps. `laps` (`n`, `debut_s`, `fin_s`) et `corners`
    (`id`, `debut_pct`, `fin_pct`) : ceux des passages. Hors d'un tour, rien n'est gardé."""
    s = Signals(channels, settings or Settings(), front_weight, reference)
    brakes = _brake(s)
    pct = channels.get("lap_pct") or [None] * s.n
    out = []
    for x in brakes + _throttle(s, brakes) + balance(s, brakes):
        a, b = x["i"], x["j"]
        lap = next((lp["n"] for lp in laps if lp.get("debut_s") is not None and lp.get("fin_s") is not None
                    and lp["debut_s"] <= s.t[a] < lp["fin_s"]), None)
        p = pct[a]
        if lap is None or p is None:
            continue
        corner = next((v["id"] for v in corners if v["debut_pct"] <= p < v["fin_pct"]), corners[-1]["id"] if corners else None)
        out.append({"kind": x["kind"], "track": KINDS[x["kind"]][0], "lap": lap, "corner": corner,
                    "start_s": rounded(s.t[a]), "end_s": rounded(s.t[b]), "start_m": rounded(p * length_m, 1),
                    "measures": x["measures"]})
    out.sort(key=lambda e: (e["start_s"], e["track"], e["kind"]))
    return out
