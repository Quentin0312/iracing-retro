"""Pilotage virage par virage : la télémétrie découpée en passages.

À partir des voies de ma voiture (telemetrie.json.gz, voir extraction.py), des
tours et du découpage en virages de l'analyse de performance (`iretro.perf`) :
chaque passage dans chaque virage, avec ses indicateurs de pilotage (où et
combien je freine, vitesse mini, remise des gaz, roue libre, rapport, volant).

Les virages sont ceux de l'analyse de performance (mêmes tronçons, mêmes
identifiants « V3 », mêmes numéros de tour), si bien qu'un passage `V3-T5` de
`analyse.json` et de `pilotage.json` est le même. Positions en mètres depuis
la ligne, temps en secondes de session.

Entrées : les tours au format de course.json (`n`, `debut_s`, `fin_s`) et les
virages au format du découpage (`id`, `debut_pct`, `fin_pct`, `apex_pct`).
Sorties : clés en anglais (format iretro.pilotage, docs/format-telemetrie.md).
"""
from __future__ import annotations

import bisect
import statistics

from ..iracing_laps import counted_between, counted_rises
from ..perf.analyse import drop_lost_control
from ..values import rounded

BRAKE_ON = 0.05             # frein enfoncé à plus de 5 % : je freine
BRAKE_OFF = 0.02
FULL_THROTTLE = 0.95        # pleine charge
LIFTED = 0.10               # pied levé
OFF_TRACK = 0
PIT_SURFACES = (1, 2)
MAX_GAP_S = 0.5             # trou de télémétrie au-delà duquel une borne n'est pas datée


# ---------------------------------------------------------------- tours

def tours_depuis_telemetrie(ch: dict) -> list[dict]:
    """Tours vus par la télémétrie seule (sans course.json) : un tour à chaque
    passage de la ligne, numéroté par la voie `lap` d'iRacing. Même forme que
    les tours de course.json (n, debut_s, fin_s)."""
    lap = ch.get("lap") or [None] * len(ch["t"])
    out = []
    lignes = passages_ligne(ch["t"], ch["lap_pct"])
    for (i, debut), (_, fin) in zip(lignes, lignes[1:]):
        n = lap[i] if lap[i] is not None else len(out) + 1
        out.append({"n": n, "debut_s": debut, "fin_s": fin})
    return out


def passages_ligne(t: list[float], p: list[float | None]) -> list[tuple[int, float]]:
    """Mes passages de la ligne : l'échantillon qui la suit, et l'instant interpolé. Pile sur la ligne, un échantillon
    peut manquer (0,99982 puis rien puis 0,00018 : 3 vraies courses sur 7), le passage reste vu."""
    out, avant = [], None
    for i, b in enumerate(p):
        if b is None:
            continue
        if avant is not None and p[avant] - b > 0.5 and (avant == i - 1 or t[i] - t[avant] <= MAX_GAP_S):
            w = (1.0 - p[avant]) / (b + 1.0 - p[avant])
            out.append((i, t[avant] + w * (t[i] - t[avant])))
        avant = i
    return out


# ---------------------------------------------------------------- passages

class Tour:
    """Échantillons d'un tour, avec une position continue en mètres depuis la ligne."""

    def __init__(self, ch: dict, longueur: float, debut_s: float, fin_s: float):
        t = ch["t"]
        i0 = max(0, bisect.bisect_left(t, debut_s) - 1)
        i1 = min(len(t), bisect.bisect_right(t, fin_s) + 1)
        self.idx = list(range(i0, i1))
        self.t = [t[i] for i in self.idx]
        # l'avancement repasse de 1 à 0 sur la ligne : on le rend continu, en
        # partant de l'échantillon juste avant le début du tour (encore à ~0,99)
        self.x = []
        decalage, prec = None, None
        for i in self.idx:
            p = ch["lap_pct"][i]
            if p is None:
                self.x.append(None)
                continue
            if decalage is None:
                decalage = -1.0 if (p > 0.5 and t[i] <= debut_s + 1.0) else 0.0
            elif prec - p > 0.5:
                decalage += 1.0
            prec = p
            self.x.append((p + decalage) * longueur)
        self.ch = ch
        self.debut_s, self.fin_s = debut_s, fin_s

    def instant(self, x: float) -> float | None:
        """Instant où la voiture passe à la position x (m), par interpolation."""
        for k in range(1, len(self.x)):
            a, b = self.x[k - 1], self.x[k]
            if a is None or b is None:
                continue
            if a <= x <= b and b > a:
                if self.t[k] - self.t[k - 1] > MAX_GAP_S:
                    return None
                return self.t[k - 1] + (x - a) / (b - a) * (self.t[k] - self.t[k - 1])
        return None

    def entre(self, ta: float, tb: float) -> list[int]:
        """Positions (dans le tour) des échantillons entre deux instants."""
        return [k for k, x in enumerate(self.t) if ta <= x <= tb and self.x[k] is not None]


def _val(ch, nom, i):
    col = ch.get(nom)
    return None if col is None else col[i]


def indicateurs(tr: Tour, ks: list[int]) -> dict:
    """Indicateurs de pilotage sur les échantillons ks d'un passage."""
    ch = tr.ch
    idx = [tr.idx[k] for k in ks]
    X = [tr.x[k] for k in ks]
    T = [tr.t[k] for k in ks]
    vit = [_val(ch, "speed_kmh", i) for i in idx]
    frein = [_val(ch, "brake", i) or 0.0 for i in idx]
    gaz = [_val(ch, "throttle", i) for i in idx]
    out: dict = {}
    if vit and vit[0] is not None and all(x is not None for x in vit):
        kmin = min(range(len(vit)), key=lambda k: vit[k])
        out.update(entry_speed_kmh=rounded(vit[0], 1), min_speed_kmh=rounded(vit[kmin], 1), min_speed_m=rounded(X[kmin], 1),
                   exit_speed_kmh=rounded(vit[-1], 1))
    else:
        kmin = len(X) // 2
    # freinage : la première phase de frein du passage
    k0 = next((k for k, f in enumerate(frein) if f >= BRAKE_ON), None)
    if k0 is not None:
        k1 = k0
        while k1 + 1 < len(frein) and frein[k1 + 1] >= BRAKE_OFF:
            k1 += 1
        pas = range(k0, min(k1 + 1, len(T) - 1))
        out["braking"] = {
            "start_m": rounded(X[k0], 1), "end_m": rounded(X[k1], 1), "duration_s": rounded(sum(T[k + 1] - T[k] for k in pas)),
            "peak_pct": rounded(100 * max(frein[k0:k1 + 1]), 1),
            "mean_pct": rounded(100 * statistics.fmean(frein[k0:k1 + 1]), 1),
            "start_speed_kmh": rounded(vit[k0], 1) if vit[k0] is not None else None,
            "distance_m": rounded(X[k1] - X[k0], 1),
            "abs_s": rounded(sum(T[k + 1] - T[k] for k in pas if _val(ch, "abs_active", idx[k])))
            if ch.get("abs_active") else None,
        }
    else:
        out["braking"] = None
    if gaz and all(g is not None for g in gaz):
        # pied levé sans freiner (courbe rapide)
        kl = next((k for k in range(kmin + 1) if gaz[k] < 0.5), None)
        out["lift_m"] = rounded(X[kl], 1) if kl is not None and k0 is None and ch.get("brake") else None
        kp = next((k for k in range(kmin, len(gaz)) if gaz[k] >= FULL_THROTTLE), None)
        out["full_throttle_m"] = rounded(X[kp], 1) if kp is not None else None
        out["coast_s"] = rounded(sum(T[k + 1] - T[k] for k in range(len(T) - 1)
                                if gaz[k] < LIFTED and frein[k] < BRAKE_ON)) if ch.get("brake") else None
        out["full_throttle_share_pct"] = rounded(100 * sum(T[k + 1] - T[k] for k in range(len(T) - 1)
                                                      if gaz[k] >= FULL_THROTTLE) / max(1e-9, T[-1] - T[0]), 1)
    rap = [x for x in (_val(ch, "gear", i) for i in idx) if x is not None and x > 0]
    out["min_gear"] = min(rap) if rap else None
    vol = [abs(x) for x in (_val(ch, "steering_deg", i) for i in idx) if x is not None]
    out["max_steering_deg"] = rounded(max(vol), 1) if vol else None
    return out


def passages(ch: dict, longueur: float, tours: list[dict], virages: list[dict]) -> list[dict]:
    """Chaque passage de chaque virage, tour par tour."""
    out, incidents = [], counted_rises(ch)
    for tour in tours:
        if tour.get("debut_s") is None or tour.get("fin_s") is None:
            continue
        tr = Tour(ch, longueur, tour["debut_s"], tour["fin_s"])
        if len(tr.t) < 3:
            continue
        for vir in virages:
            xa, xb = vir["debut_pct"] * longueur, vir["fin_pct"] * longueur
            ta = tour["debut_s"] if vir["debut_pct"] == 0.0 else tr.instant(xa)
            tb = tour["fin_s"] if vir["fin_pct"] == 1.0 else tr.instant(xb)
            p = {"id": f"{vir['id']}-T{tour['n']}", "corner": vir["id"], "lap": tour["n"],
                 "start_s": rounded(ta), "end_s": rounded(tb), "time_s": None}
            if ta is None or tb is None or tb <= ta:
                p.update(clean=False, off_track=None, pit=None)
                out.append(p)
                continue
            ks = tr.entre(ta, tb)
            surf = [_val(ch, "track_surface", tr.idx[k]) for k in ks]
            stand = [_val(ch, "on_pit_road", tr.idx[k]) for k in ks]
            p["time_s"] = rounded(tb - ta)
            p["off_track"] = any(s == OFF_TRACK for s in surf)
            p["pit"] = any(bool(s) for s in stand) or any(s in PIT_SURFACES for s in surf)
            p["clean"] = (tour["n"] > 1 and not p["off_track"] and not p["pit"] and len(ks) >= 3
                          and not counted_between(incidents, ta, tb))
            if len(ks) >= 3:
                p.update(indicateurs(tr, ks))
            out.append(p)
    drop_lost_control(out, corner="corner", speed="min_speed_kmh", clean="clean")
    return out


# ---------------------------------------------------------------- traces

TRACE_CHANNELS = ("speed_kmh", "throttle", "brake", "steering_deg", "gear")


def trace(ch: dict, longueur: float, tour: dict, xa: float, xb: float, pas_m: float = 5.0) -> dict:
    """Voies d'un passage rééchantillonnées tous les pas_m mètres (de xa à xb) :
    de quoi superposer deux passages sur un graphique, quelle que soit leur vitesse."""
    tr = Tour(ch, longueur, tour["debut_s"], tour["fin_s"])
    pts = [(x, k) for k, x in enumerate(tr.x) if x is not None]
    xs = [x for x, _ in pts]
    grille = [xa + i * pas_m for i in range(int((xb - xa) / pas_m) + 1)]
    noms = [n for n in TRACE_CHANNELS if ch.get(n)]
    out: dict = {"x_m": [rounded(x, 1) for x in grille], "t_s": []}
    for n in noms:
        out[n] = []
    t0 = None
    for x in grille:
        j = min(max(bisect.bisect_left(xs, x), 1), len(xs) - 1)
        a, b = pts[j - 1][1], pts[j][1]
        w = 0.0 if tr.x[b] == tr.x[a] else max(0.0, min(1.0, (x - tr.x[a]) / (tr.x[b] - tr.x[a])))
        t = tr.t[a] + w * (tr.t[b] - tr.t[a])
        t0 = t if t0 is None else t0
        out["t_s"].append(rounded(t - t0))
        for n in noms:
            va, vb = ch[n][tr.idx[a]], ch[n][tr.idx[b]]
            if va is None or vb is None:
                out[n].append(None)
            elif n == "gear":
                out[n].append(va if w < 0.5 else vb)
            else:
                out[n].append(rounded(va + w * (vb - va), 3 if n in ("throttle", "brake") else 1))
    return out
