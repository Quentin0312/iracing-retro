"""Ralentissements anormaux et sorties de piste d'une voiture, la mienne ou une autre : la matière
première des fautes (`faults.py`) et des incidents évités (`avoided.py`).

Un ralentissement est un dictionnaire (`anomalies`) : indices et instants de début et de fin, temps
perdu, vitesse la plus basse, sortie de piste, dégâts. Sa fenêtre (`incident_window`) va de la perte de
contrôle au retour à un rythme normal.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import IN_PIT_STALL, OFF_TRACK, Trace
from .race import Race, runs
from .settings import Settings


def at_pace_s(trace: Trace, car: int, k0: int, s: Settings, until_s: float = float("inf")) -> float | None:
    """Premier instant à partir de l'échantillon k0 où la voiture roule à son rythme : au moins
    onset_ratio de sa vitesse habituelle pendant pace_s. Cherché jusqu'à until_s ; None sinon."""
    v, t = trace.speed(car), trace.t
    since = None
    for k in range(k0, len(t)):
        if t[k] > until_s:
            break
        exp = trace.expected_speed(car, k) or 0
        if v[k] is not None and exp > 0 and v[k] >= s.onset_ratio * exp:
            since = t[k] if since is None else since
            if t[k] - since >= s.pace_s:
                return since
        else:
            since = None
    return None


def _for_pits(trace: Trace, car: int, a: int, b: int, s: Settings) -> bool:
    """Ce ralentissement (échantillons a à b) est celui d'un arrêt au stand : il dure jusqu'à l'entrée dans la voie, ou
    commence à la sortie (Oulton Park : 36 à 60 % de son habitude dans les 3 s avant l'entrée), au plus pit_margin_s.
    Presque arrêtée (sous spin_ratio), la voiture y a eu un accident ; posée à son stand, elle a été remorquée.
    Un choc qui ralentit juste avant l'entrée se confond avec un freinage : seule la télémétrie le dit (`impacts.py`)."""
    t, v = trace.t, trace.speed(car)
    stopped = [k for k in range(a, b + 1) if v[k] is not None and v[k] < s.spin_ratio * (trace.expected_speed(car, k) or 0)]
    if stopped or t[b] - t[a] > s.pit_margin_s:
        return False
    after = range(b + 1, trace.index_at(t[b] + s.slow_min_s) + 1)
    before = range(a - 1, trace.index_at(t[a] - s.slow_min_s) - 1, -1)
    lane = [next((k for k in ks if trace.pit[car][k]), None) for ks in (after, before)]
    return any(k is not None and trace.surface[car][k] != IN_PIT_STALL for k in lane)


def anomalies(trace: Trace, race: Race, car: int, s: Settings) -> list[dict]:
    """Ralentissements anormaux et sorties de piste d'une voiture, fusionnés. Cherchés dès que la
    voiture a pris son rythme après le départ (décision du 21/12, écart N°13), au plus tard
    pace_max_s après : la lente montée en vitesse d'un départ arrêté n'est pas un ralentissement, mais
    un accrochage au premier virage en est un. `pits` : elle ne ralentit que pour son arrêt au stand (`_for_pits`)."""
    v = trace.speed(car)
    end = race.finish_s.get(car, trace.t[-1])
    t = trace.t
    # au plus tard pace_max_s après le départ : une voiture prise dans un accordéon, ou accrochée
    # avant d'avoir pris son rythme, n'échappe pas à la détection (comme avant la décision du 21/12)
    paced = at_pace_s(trace, car, trace.index_at(race.start_s), s, until_s=race.start_s + s.pace_max_s)
    paced = min(paced, race.start_s + s.pace_max_s) if paced is not None else race.start_s + s.pace_max_s
    usable = [paced <= t[k] <= end and trace.on_track(car, k) for k in range(len(t))]
    slow = [usable[k] and v[k] is not None and v[k] < s.slow_ratio * (trace.expected_speed(car, k) or 0)
            for k in range(len(t))]
    off = [usable[k] and trace.surface[car][k] == OFF_TRACK for k in range(len(t))]
    stops = [(a, b) for a, b in runs(slow, t, s.slow_min_s, s.slow_min_s) if _for_pits(trace, car, a, b, s)]
    for a, b in stops:   # à part : une faute juste avant l'arrêt garde ses propres instants
        slow[a:b + 1] = [False] * (b + 1 - a)
    spans = runs(slow, t, s.slow_min_s) + runs(off, t, s.offtrack_min_s)
    spans.sort()
    merged: list[list[int]] = []
    for a, b in spans:
        if merged and t[a] - t[merged[-1][1]] <= s.incident_merge_s:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out = []
    for a, b, pits in sorted([(a, b, False) for a, b in merged] + [(a, b, True) for a, b in stops]):
        lost, min_ratio = 0.0, 1.0
        for k in range(a, b + 1):
            exp = trace.expected_speed(car, k) or 0
            if exp > 0 and v[k] is not None:
                ratio = max(0.0, v[k] / exp)
                min_ratio = min(min_ratio, ratio)
                if k > a:
                    lost += max(0.0, 1.0 - ratio) * (t[k] - t[k - 1])
        out.append({
            "a": a, "b": b, "start": t[a], "end": t[b], "time_lost_s": round(lost, 1),
            "min_speed_ratio": round(min_ratio, 2),
            "off_track": any(off[a:b + 1]), "slow": any(slow[a:b + 1]), "pits": pits,
        })

    def median_ratio(k_from: int, t_from: float, t_to: float) -> tuple[float | None, float]:
        """Vitesse médiane / vitesse habituelle entre t_from et t_to (en course, hors stand), et le
        temps perdu face à l'habituelle sur ce tronçon ; None sous 5 échantillons."""
        ratios, lost_ = [], 0.0
        for k in range(max(1, k_from), len(t)):
            if t[k] > t_to:
                break
            exp = trace.expected_speed(car, k) or 0
            if t[k] < t_from or exp <= 0 or v[k] is None or not usable[k]:
                continue
            r = max(0.0, v[k] / exp)
            ratios.append(r)
            lost_ += max(0.0, 1.0 - r) * (t[k] - t[k - 1])
        ratios.sort()
        return (ratios[len(ratios) // 2] if len(ratios) >= 5 else None), lost_

    # Rythme après l'incident : une voiture qui reste lente après un choc est abîmée
    # (ex. roue tordue dans un pneu de chicane, puis roue qui casse un tour plus loin). Comparé au
    # rythme juste avant la faute (décision du 21/12) : dans le trafic du premier tour, une voiture
    # qui roulait déjà sous son habitude avant la faute n'est pas abîmée pour autant.
    for i, inc in enumerate(out):
        # avant la perte de contrôle (au plus onset_lookback_s avant le ralentissement), après la faute précédente
        # (sans référence si la faute précédente coupe la fenêtre : la voiture y remonte en vitesse)
        to = inc["start"] - s.onset_lookback_s
        since = to - s.pace_before_s
        before = None
        if not i or out[i - 1]["end"] <= since:
            before, _ = median_ratio(trace.index_at(since), since, to)
        inc["pace_before"] = round(before, 2) if before is not None else None
        window_s = s.damage_window_s * trace.track.pace_at(inc["end"])   # la même route, sur une piste plus lente
        stop = min(inc["end"] + 1.0 + window_s, out[i + 1]["start"] if i + 1 < len(out) else end)
        median, lost_after = median_ratio(inc["b"] + 1, t[inc["b"]] + 1.0, stop)
        inc["pace_after"] = round(median, 2) if median is not None else None
        inc["damage"] = median is not None and median / min(1.0, before or 1.0) < s.damage_ratio
        inc["time_lost_after_s"] = round(lost_after, 1) if inc["damage"] else 0.0
    return out


def loss_of_control_onset(trace: Trace, car: int, inc: dict, s: Settings, floor: int = 0) -> int:
    """Indice où la voiture commence à perdre de la vitesse, avant le ralentissement franc.

    Un incident n'est repéré qu'une fois la vitesse sous 60 % de la normale ; la
    perte de contrôle commence plus tôt, dès que la voiture passe sous 90 %. C'est
    à cet instant qu'il faut regarder qui était là : les voitures qui arrivent
    ensuite ne font que rattraper une voiture déjà en perdition. La recherche
    s'arrête à floor (fin de l'incident précédent) et hors de la piste (stand)."""
    v, t, a = trace.speed(car), trace.t, inc["a"]
    k = a
    while k > floor + 1 and t[a] - t[k - 1] <= s.onset_lookback_s:
        exp = trace.expected_speed(car, k - 1) or 0
        if v[k - 1] is None or exp <= 0 or v[k - 1] >= s.onset_ratio * exp or not trace.on_track(car, k - 1):
            break
        k -= 1
    return k


def recovered_s(trace: Trace, car: int, inc: dict, s: Settings) -> float:
    """Retour à un rythme normal après un incident (`at_pace_s`), au plus recovery_max_s après sa fin."""
    t, b = trace.t, inc["b"]
    back = at_pace_s(trace, car, b, s, until_s=t[b] + s.recovery_max_s)
    return back if back is not None else min(t[-1], t[b] + s.recovery_max_s)


def incident_window(trace: Trace, car: int, inc: dict, s: Settings, floor: int = 0) -> tuple[float, float]:
    """Une seule fenêtre pour un incident (règle 2) : de la perte de contrôle au retour à un rythme normal."""
    return trace.t[loss_of_control_onset(trace, car, inc, s, floor)], recovered_s(trace, car, inc, s)


def fault_windows(trace: Trace, s: Settings, incs: list[dict]) -> list[tuple[int, tuple[float, float]]]:
    """Mes ralentissements anormaux, chacun avec l'indice de ma perte de contrôle et sa fenêtre
    (`incident_window`) ; la perte de contrôle n'est pas cherchée avant la fin du précédent."""
    out, prev_b = [], 0
    for inc in incs:
        k0 = loss_of_control_onset(trace, trace.player, inc, s, floor=prev_b)
        prev_b = inc["b"]
        out.append((k0, (trace.t[k0], recovered_s(trace, trace.player, inc, s))))
    return out


def in_trouble(inc: dict, s: Settings) -> bool:
    """Voiture en perdition : assez de temps perdu, ou presque arrêtée (même seuil pour l'incident
    évité et la voiture en difficulté, décision du 21/12, écart N°18). Une voiture qui sort un peu
    large, sous la pression par exemple, n'en est pas une : la passer est un vrai dépassement."""
    return inc["time_lost_s"] >= s.in_trouble_lost_s or inc["min_speed_ratio"] < s.in_trouble_ratio
