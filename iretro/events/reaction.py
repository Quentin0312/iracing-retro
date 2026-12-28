"""Ma réaction à l'incident d'une autre voiture (règle 1 de la conception du 20/12/2026).

Quand une voiture perd le contrôle devant moi, ce que j'ai fait en la passant décide si l'incident
me concerne : rien (je passe à mon rythme), une réaction (je lève, je freine, je m'écarte) ou un
contact. Ici, les deux premiers cas, mesurés à l'endroit de l'incident :

- dans le replay : le temps que je mets à franchir ce bout de piste face à mes autres tours au même
  endroit, et ma vitesse la plus basse face à celle que j'ai d'habitude là ;
- dans la télémétrie de ma voiture (.ibt), quand elle existe : un coup de volant ou un freinage
  hors de ce que je fais d'habitude au même endroit. Sans elle, un écart sans perte de temps ne se
  voit pas (le replay ne donne pas la place dans la largeur de la piste).

Le contact se juge avec mes propres incidents (`faults.detect_my_incidents`).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
import statistics
from dataclasses import dataclass

from ..trace import Trace
from ..track_state import TrackState

NONE, REACTION, CONTACT = "none", "reaction", "contact"
TELEMETRY_BINS = 400     # pas de comparaison de la télémétrie le long du tour (~10 m sur 4 km)
# Chiffres qui justifient le jugement (réaction, verdict d'iRacing), ajoutés aux `details` d'events.json (docs/format-events.md)
EVIDENCE_KEYS = ("my_min_speed_pct", "usual_min_speed_pct", "compared_laps", "reaction_delay_s",
                 "steering_dev_deg", "brake_dev",
                 "iracing_events", "replay_kind")   # verdict d'iRacing (verdict.py)


@dataclass
class Reaction:
    """Ce que j'ai fait en passant l'incident d'une autre voiture."""
    my_reaction: str | None          # NONE ou REACTION ; None si rien n'a pu être mesuré
    cost_s: float | None             # temps perdu face à mes autres tours au même endroit
    evidence: dict                   # chiffres qui justifient le jugement
    sources: list[str]               # d'où vient le jugement : "replay", "telemetry"


def _ratio_min(trace: Trace, car: int, d0: float, d1: float) -> float | None:
    """Ma vitesse la plus basse entre les distances d0 et d1, rapportée à ma vitesse habituelle là."""
    v, dist, out = trace.speed(car), trace.dist[car], None
    k = bisect.bisect_left(trace.t, trace.time_at_dist(car, d0) or trace.t[0])
    while k < len(dist):
        dk = dist[k]
        if dk is not None and dk > d1:
            break
        if dk is not None and dk >= d0 and v[k] is not None:
            exp = trace.expected_speed(car, k)
            if exp:
                r = max(0.0, v[k] / exp)
                out = r if out is None else min(out, r)
        k += 1
    return out


def _span_s(trace: Trace, car: int, d0: float, d1: float) -> float | None:
    a, b = trace.time_at_dist(car, d0), trace.time_at_dist(car, d1)
    return None if a is None or b is None or b <= a else b - a


def other_laps(trace: Trace, car: int, d0: float, d1: float, excluded: list[tuple[float, float]], end_s: float,
               track: TrackState | None = None) -> list[tuple[float, float]]:
    """Le même bout de piste [d0, d1] dans mes autres tours : hors premier tour, stand, mes propres
    incidents (`excluded`, en temps) et après l'arrivée. Distances décalées d'un nombre entier de tours. Quand la
    piste change, ceux où elle était dans le même état, s'il y en a au moins deux."""
    last = max((x for x in trace.dist[car] if x is not None), default=0.0)
    out = []
    for shift in range(-int(d1) - 1, int(last) + 2):
        if shift == 0:
            continue
        a, b = d0 + shift, d1 + shift
        if a < 1.0 or b > last:
            continue
        ta, tb = trace.time_at_dist(car, a), trace.time_at_dist(car, b)
        if ta is None or tb is None or tb > end_s or any(x <= tb and y >= ta for x, y in excluded):
            continue
        k0, k1 = trace.index_at(ta), trace.index_at(tb)
        if any(trace.pit[car][k] for k in range(k0, k1 + 1)):
            continue
        out.append((a, b))
    here = trace.time_at_dist(car, d0)
    if track is None or here is None:
        return out
    alike = [(a, b) for a, b in out if track.alike(here, trace.time_at_dist(car, a))]
    return alike if len(alike) >= 2 else out


def replay_reaction(trace: Trace, car: int, onset_s: float, until_s: float, excluded: list[tuple[float, float]],
                    end_s: float, speed_drop: float, onset_ratio: float, track: TrackState | None = None) -> dict:
    """Mesures du replay sur le bout de piste que je parcours entre onset_s et until_s."""
    k0, k1 = trace.index_at(onset_s), trace.index_at(until_s)
    d0, d1 = trace.dist[car][k0], trace.dist[car][k1]
    if d0 is None or d1 is None or d1 <= d0:
        return {}
    here = _span_s(trace, car, d0, d1)
    mine = _ratio_min(trace, car, d0, d1)
    laps = other_laps(trace, car, d0, d1, excluded, end_s, track)

    def scale(a: float) -> float:   # la piste a pu changer depuis ce tour-là : son temps, ramené à cet instant
        return track.scale(trace.t[k0], trace.time_at_dist(car, a)) if track else 1.0

    spans = [x * scale(a) for a, b in laps if (x := _span_s(trace, car, a, b)) is not None]
    usual = [x / scale(a) for a, b in laps if (x := _ratio_min(trace, car, a, b)) is not None]
    out = {"my_min_speed_pct": None if mine is None else round(mine * 100),
           "usual_min_speed_pct": round(statistics.median(usual) * 100) if usual else None,
           "compared_laps": len(spans)}
    out["cost_s"] = round(here - statistics.median(spans), 2) if here is not None and len(spans) >= 2 else None
    out["slower"] = mine is not None and mine < (statistics.median(usual) if usual else 1.0) - speed_drop
    # « De dernier moment » : délai entre la perte de contrôle de l'autre et mon premier ralentissement
    v = trace.speed(car)
    for k in range(k0, k1 + 1):
        exp = trace.expected_speed(car, k)
        if v[k] is not None and exp and v[k] < onset_ratio * exp:
            out["reaction_delay_s"] = round(trace.t[k] - onset_s, 2)
            break
    return out


def _bins(channels: dict, t0: float, t1: float) -> dict[int, tuple[float, float]]:
    """(volant, frein) médians de la télémétrie entre t0 et t1, pour chaque position sur le tour."""
    t, pct = channels.get("t") or [], channels.get("lap_pct") or []
    steer, brake = channels.get("steering_deg") or [], channels.get("brake") or []
    raw: dict[int, list[tuple[float, float]]] = {}
    for i in range(bisect.bisect_left(t, t0), bisect.bisect_right(t, t1)):
        if i >= len(pct) or pct[i] is None:
            continue
        s = steer[i] if i < len(steer) and steer[i] is not None else 0.0
        b = brake[i] if i < len(brake) and brake[i] is not None else 0.0
        raw.setdefault(int(pct[i] * TELEMETRY_BINS) % TELEMETRY_BINS, []).append((s, b))
    return {k: (statistics.median(x[0] for x in xs), statistics.median(x[1] for x in xs)) for k, xs in raw.items()}


def _outside(x: float, usual: list[float]) -> float:
    """De combien x sort de ce que je fais d'habitude (du plus petit au plus grand de mes autres tours)."""
    return max(0.0, x - max(usual), min(usual) - x)


def telemetry_reaction(channels: dict | None, onset_s: float, until_s: float,
                       usual_spans: list[tuple[float, float]], steer_deg: float, brake: float, min_laps: int,
                       min_bins: int = 3) -> dict:
    """Coup de volant ou freinage hors de mon habitude, par la télémétrie de ma voiture.

    Pour chaque position du tour franchie entre onset_s et until_s (~10 m), mon volant et mon frein
    sont comparés à ce que je fais au même endroit dans mes autres tours (`usual_spans`, en temps) :
    l'écart compte seulement au-delà du plus petit et du plus grand de ces tours, pour ne pas
    prendre un point de freinage décalé de quelques mètres pour une réaction. Réaction si l'écart
    dépasse `steer_deg` degrés ou `brake` (0 à 1) sur au moins `min_bins` positions (~30 m). Seuils
    vérifiés sur les deux premières courses avec .ibt (Oulton Park, 20/12/2026) : 2 à 3 % des passages
    normaux les dépassent, le seul vrai freinage d'évitement aussi. Aucun coup de volant d'évitement
    dans ces courses : le seuil du volant reste à confirmer.

    Rien à moins de `min_laps` autres tours : mon habitude y paraît trop étroite. Sur les 15 courses avec .ibt, 4 % des
    passages normaux dépassent ces seuils face à 5 tours, 9 % face à 3, 19 % face à 2 (28/12/2026)."""
    if not channels or not channels.get("t") or not channels.get("lap_pct") or len(usual_spans) < min_laps:
        return {}
    if not channels.get("steering_deg") and not channels.get("brake"):
        return {}
    here = _bins(channels, onset_s, until_s)
    usual: dict[int, list[tuple[float, float]]] = {}
    for a, b in usual_spans:
        for k, x in _bins(channels, a, b).items():
            usual.setdefault(k, []).append(x)
    steer_dev = brake_dev = 0.0
    over = 0
    compared = 0
    for k, (sk, bk) in here.items():
        ref = usual.get(k)
        if not ref or len(ref) < 2:
            continue
        compared += 1
        ds, db = _outside(sk, [x[0] for x in ref]), max(0.0, bk - max(x[1] for x in ref))
        steer_dev, brake_dev = max(steer_dev, ds), max(brake_dev, db)
        over += ds > steer_deg or db > brake
    if not compared:
        return {}
    return {"steering_dev_deg": round(steer_dev, 1), "brake_dev": round(brake_dev, 2), "reacted": over >= min_bins}


def measure(trace: Trace, car: int, onset_s: float, until_s: float, excluded: list[tuple[float, float]],
            end_s: float, settings, channels: dict | None = None, track: TrackState | None = None) -> Reaction:
    """Ma réaction (`car` : ma voiture) à un incident qui commence à onset_s, mesurée jusqu'à
    until_s (le temps de passer l'endroit). `settings` : les seuils de `settings.Settings`."""
    s = settings
    rep = replay_reaction(trace, car, onset_s, until_s, excluded, end_s, s.reaction_speed_drop, s.onset_ratio, track)
    measured = bool(rep)
    cost = rep.get("cost_s")
    reacted = (cost is not None and cost >= s.reaction_cost_s) or bool(rep.get("slower"))
    evidence = {k: v for k, v in rep.items() if k not in ("cost_s", "slower")}
    sources = ["replay"]
    k0, k1 = trace.index_at(onset_s), trace.index_at(until_s)
    d0, d1 = trace.dist[car][k0], trace.dist[car][k1]
    if channels and d0 is not None and d1 is not None and d1 > d0:
        spans = [(trace.time_at_dist(car, a), trace.time_at_dist(car, b))
                 for a, b in other_laps(trace, car, d0, d1, excluded, end_s, track)]
        # un geste ne se ramène pas d'une piste à l'autre, comme un temps : seuls comptent les tours sur la même
        spans = [(a, b) for a, b in spans if a is not None and b is not None and (track is None or track.alike(onset_s, a))]
        tel = telemetry_reaction(channels, onset_s, until_s, spans, s.reaction_steer_deg, s.reaction_brake, s.reaction_telemetry_laps)
        if tel:
            measured = True
            sources.append("telemetry")
            reacted = reacted or tel["reacted"]
            evidence.update({k: v for k, v in tel.items() if k != "reacted"})
    if not measured:   # rien de mesurable (trou dans le replay) : réaction inconnue, pas « aucune »
        return Reaction(None, None, {}, sources)
    if not reacted:
        evidence.pop("reaction_delay_s", None)
    return Reaction(REACTION if reacted else NONE, cost, evidence, sources)
