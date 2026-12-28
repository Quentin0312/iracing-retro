"""Tours et secteurs de chaque voiture, et ce qui fait un tour propre (`is_clean_lap`, seule
définition de l'outil)."""
from __future__ import annotations

import statistics

from .. import compat, iracing_laps
from ..trace import OFF_TRACK, Standing, Trace
from ..values import rounded

MIN_UNFINISHED_LAP = 0.02  # part de tour sous laquelle un tour inachevé n'est pas noté
BEST_LAP_TOL_S = 0.002     # deux temps au tour égaux (iRacing les donne au 1/10 000 s)


def sector_starts(session: dict) -> tuple[list[float], str]:
    secs = compat.as_list(compat.get(session, "SplitTimeInfo", "Sectors"))
    starts = sorted({p for p in (compat.to_float(compat.get(s, "SectorStartPct")) for s in secs)
                     if p is not None and 0.0 <= p < 1.0})
    if starts and starts[0] == 0.0 and len(starts) >= 2:
        return starts, "SplitTimeInfo"
    return [0.0, 1 / 3, 2 / 3], "découpage égal (secteurs officiels absents de la trace)"


def _official_times(rows: list[dict], car: int, trace: Trace, t1: float) -> float | None:
    """CarIdxLastLapTime juste après le passage de la ligne, s'il a changé."""
    if "CarIdxLastLapTime" not in rows[0]:
        return None

    def at(time_s):
        v = compat.to_float(compat.get(rows[trace.index_at(time_s)], "CarIdxLastLapTime", car))
        return v if v and v > 0 else None

    after, before = at(t1 + 3.0), at(t1 - 3.0)
    return rounded(after) if after and after != before else None


def best_lap_verdict(rows: list[dict], trace: Trace, car: int, t1: float, official: float | None) -> bool | None:
    """Ce que le meilleur tour d'iRacing (CarIdxBestLapTime) dit du tour qui finit à t1 :
    True s'il le retient, False si le tour, plus rapide que le meilleur d'avant, n'est pas
    retenu (iRacing l'a invalidé), None s'il ne dit rien (tour plus lent que le meilleur)."""
    if official is None or "CarIdxBestLapTime" not in rows[0]:
        return None

    def at(time_s):
        if time_s > trace.t[-1]:
            return None
        v = compat.to_float(compat.get(rows[trace.index_at(time_s)], "CarIdxBestLapTime", car))
        return v if v and v > 0 else None

    before, after = at(t1 - 3.0), at(t1 + 3.0)
    if before is not None and abs(before - official) < BEST_LAP_TOL_S:
        return None  # égal au meilleur d'avant : retenu ou non, le meilleur tour ne change pas
    if after is not None and abs(after - official) < BEST_LAP_TOL_S and (before is None or before > official - BEST_LAP_TOL_S):
        return True
    if before is not None and official < before - BEST_LAP_TOL_S and after is not None \
            and abs(after - before) < BEST_LAP_TOL_S:
        return False
    return None


def is_clean_lap(counted: bool | None, n: int, pit: bool, untimed: bool, sectors: list) -> bool:
    """**Tour propre**, seule définition de l'outil (vocabulaire de la spec de l'appli) : tour compté
    par iRacing (ni sortie de piste ni incident selon son jugement, `counted`), hors premier tour,
    hors stand, chronométré, avec tous ses secteurs. La pression, l'attaque, la défense et le trafic
    ne retirent pas le « propre » : le **tour à l'air libre** est une notion à part (`events.json`,
    `laps[].clear_air`). Écrit dans `course.json` (`propre`), servi tel quel à l'appli (`clean`),
    qui ne le recalcule jamais."""
    return bool(counted) and not (pit or untimed or n == 1 or None in sectors)


def laps_of(trace: Trace, standing: Standing, rows: list[dict], car: int, start_s: float | None, end_s: float | None,
            starts: list[float], official_laps: list[dict] | None = None, channels: dict | None = None) -> list[dict]:
    """Tours de la voiture, du départ (`start_s`, None s'il n'est pas dans le replay) à son passage sous le damier.
    Un tour dont le début n'a pas été vu n'est pas donné : il n'aurait que le temps d'un morceau.

    `propre` suit le jugement d'iRacing, source de vérité des limites de piste et des
    incidents, par ordre de préférence : son verdict tour par tour (`official_laps` : les tours
    de ce pilote dans iracing_laps.json, rapprochés par l'heure du passage de la ligne), sinon ce qu'en dit son meilleur tour
    (CarIdxBestLapTime), sinon, pour ma voiture, les points d'incident comptés dans ma télémétrie (`channels`, ses voies),
    sinon la surface relevée dans le replay (un relevé hors piste)."""
    d = [x for x in trace.dist[car] if x is not None]
    if not d:
        return []
    last = int(max(d))
    # iRacing donne-t-il les chronos de cette voiture ? (sinon on garde le temps mesuré)
    has_official = bool(rows) and "CarIdxLastLapTime" in rows[0] and any(
        (compat.to_float(compat.get(r, "CarIdxLastLapTime", car)) or 0) > 0 for r in rows)
    out = []
    t_prev = None if start_s is None else max(start_s, trace.time_at_dist(car, 0.0) or start_s)
    for n in range(1, last + 1):
        t1 = trace.time_at_dist(car, float(n))
        if t1 is None or t_prev is None:
            t_prev = t1
            continue
        if t1 <= t_prev:
            continue
        if end_s is not None and t1 > end_s + 1.0:
            break
        k0, k1 = trace.index_at(t_prev), trace.index_at(t1)
        pit = any(trace.pit[car][k] for k in range(k0, k1 + 1))
        off = any(trace.surface[car][k] == OFF_TRACK for k in range(k0, k1 + 1))
        official_time = _official_times(rows, car, trace, t1)
        # tour qu'iRacing n'a pas chronométré alors qu'il chronomètre cette voiture
        # (la trace doit durer assez après la ligne pour le savoir)
        untimed = official_time is None and has_official and t1 + 3.0 <= trace.t[-1]
        bounds = [trace.time_at_dist(car, n - 1 + b) for b in starts] + [t1]
        if n == 1:
            bounds[0] = t_prev
        sectors = [(rounded(b - a) if a is not None and b is not None and b > a else None)
                   for a, b in zip(bounds, bounds[1:])]
        verdict = iracing_laps.lap_ending_at(official_laps, t1) if official_laps else None
        if verdict is not None:
            counts, source = iracing_laps.counts_for_best_lap(verdict), "iracing"
            incidents = [e for e in verdict["events"] if e in iracing_laps.INCIDENT_EVENTS]
        else:
            incidents = iracing_laps.counted_incidents(channels, t_prev, t1)
            if incidents and off and "off_track" not in incidents:   # le compteur ne garde que le plus grave d'un enchaînement
                incidents.append("off_track")
            counts, source = best_lap_verdict(rows, trace, car, t1, official_time), "best_lap"
            if counts is None and incidents is not None:
                counts, source = not incidents, "telemetry"
            if counts is None:
                counts, source = not off, "replay"
        out.append({
            "n": n, "debut_s": rounded(t_prev), "fin_s": rounded(t1), "temps_s": rounded(t1 - t_prev),
            "temps_officiel_s": official_time,
            "secteurs_s": sectors, "position": standing.position(car, k1),
            "stand": pit, "hors_piste": off, "premier_tour": n == 1,
            "propre": is_clean_lap(counts, n, pit, untimed, sectors),
            "incident_events": incidents, "clean_source": source,
        })
        t_prev = t1
    return out


def unfinished_lap(trace: Trace, standing: Standing, car: int, laps: list[dict], start_s: float | None,
                   end_s: float | None) -> dict | None:
    """Tour commencé mais jamais terminé : la voiture s'arrête ou disparaît (sortie de piste,
    abandon, déconnexion) ou le replay finit avant qu'elle repasse la ligne. Gardé à part de
    `tours`, que l'on ne compte qu'entiers comme iRacing ; None si la voiture a pris le damier, ou si
    son début n'a pas été vu (ni départ, `start_s`, ni passage de ligne dans le replay)."""
    if end_s is not None or (start_s is None and not laps):
        return None
    t0 = laps[-1]["fin_s"] if laps else start_s
    n = laps[-1]["n"] + 1 if laps else 1
    k0 = trace.index_at(t0)
    # échantillons sur ce tour, entre les lignes n-1 et n, jusqu'à ce que la voiture disparaisse
    # (remorquée au stand, elle réapparaîtrait plus loin sur le tour sans l'avoir parcouru)
    seen = []
    for k in range(k0, len(trace.t)):
        d = trace.dist[car][k]
        if d is None:
            if seen:
                break
            continue
        if trace.t[k] > t0 and n - 1 < d < n:
            seen.append(k)
    if not seen:
        return None
    k1 = seen[-1]  # dernière fois que la voiture est vue sur ce tour
    done = max(trace.dist[car][k] for k in seen) - (n - 1)  # le plus loin qu'elle soit allée
    if done < MIN_UNFINISHED_LAP:  # simple relevé juste après la ligne
        return None
    return {
        "n": n, "start_s": rounded(t0), "end_s": rounded(trace.t[k1]), "distance": min(round(done, 3), 0.999),
        "position": standing.position(car, k1),
        "pit": any(trace.pit[car][k] for k in range(k0, k1 + 1)),
        "off_track": any(trace.surface[car][k] == OFF_TRACK for k in range(k0, k1 + 1)),
    }


def lap_summary(laps: list[dict]) -> dict:
    clean = [lap for lap in laps if lap["propre"]]
    times = [lap.get("temps_officiel_s") or lap["temps_s"] for lap in clean]
    best = min(clean, key=lambda lap: lap.get("temps_officiel_s") or lap["temps_s"], default=None)
    nsec = max((len(lap["secteurs_s"]) for lap in clean), default=0)
    best_secs = [min((lap["secteurs_s"][i] for lap in clean if lap["secteurs_s"][i] is not None), default=None)
                 for i in range(nsec)]
    return {
        "tours": len(laps), "tours_propres": len(clean),
        "meilleur_tour_s": rounded(best.get("temps_officiel_s") or best["temps_s"]) if best else None,
        "meilleur_tour_n": best["n"] if best else None,
        "tour_moyen_s": rounded(statistics.fmean(times)) if times else None,
        "tour_median_s": rounded(statistics.median(times)) if times else None,
        "regularite_s": rounded(statistics.stdev(times)) if len(times) >= 2 else None,
        "meilleurs_secteurs_s": best_secs,
        "tour_theorique_s": rounded(sum(best_secs)) if best_secs and None not in best_secs else None,
    }
