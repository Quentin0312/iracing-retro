"""Détecteurs d'événements de ma course, à partir de la trace du replay.

Déplacés tels quels de `highlights.py` (étape 1 de la centralisation, conception du 20/12/2026) :
même règles, mêmes seuils, même résultat. Un événement dit ce qui s'est passé (type, instants,
adversaire, places, étiquettes, chiffres) et son importance (`score`, de 0 à 100) ; il ne dit ni
la caméra, ni les ralentis, ni le découpage en clips, qui restent au montage (`highlights`).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass, field

from ..stands import StandSettings, pit_stops
from ..trace import OFF_TRACK, STATE_CHECKERED, STATE_RACING, Standing, Trace
from . import laps as lap_view
from . import reaction, verdict
from .verdict import MY_FAULTS
from .gaps import NeighbourGaps, chrono_gap, contested_moments

# ---------------------------------------------------------------- réglages

# Échange de places en sortie des stands : valeurs de `stands.py` (en français), noms d'events.json
EXCHANGE = {"gagne": "gained", "perdu": "lost"}
# Vitesse moyenne sur un tour quand le replay ne donne pas la longueur du circuit (≈ 145 km/h)
FALLBACK_SPEED_MS = 40.0


@dataclass
class Settings:
    confirm_pass_s: float = 2.0      # un dépassement doit tenir au moins ce temps
    pass_max_gap_s: float = 3.0      # écart max autour du croisement pour un vrai dépassement
    battle_gap_s: float = 1.0        # écart max pour parler de bataille
    battle_min_s: float = 10.0       # durée min d'une bataille
    battle_tolerance_s: float = 3.0  # trou toléré dans une bataille (écart > seuil brièvement)
    close_gap_s: float = 0.35        # « roue dans roue »
    slow_ratio: float = 0.6          # vitesse < 60 % de la normale = ralentissement anormal
    slow_min_s: float = 0.8
    offtrack_min_s: float = 0.3
    incident_merge_s: float = 3.0
    contact_length_m: float = 4.0    # contact probable : l'autre voiture à moins d'une longueur (4 m) de moi…
    contact_pass_s: float = 0.5      # … et pas seulement croisée : à cette vitesse relative, le chevauchement dure 0,5 s
    onset_ratio: float = 0.9         # la perte de contrôle commence quand ma vitesse passe sous 90 % de la normale…
    onset_lookback_s: float = 4.0    # … au plus 4 s avant le ralentissement franc
    spin_ratio: float = 0.25         # vitesse tombée sous 25 % = tête-à-queue ou arrêt (perte de contrôle)
    avoided_max_gap_s: float = 3.0   # incident d'une voiture jusqu'à 3 s devant moi
    in_trouble_lost_s: float = 2.0   # voiture en perdition (incident évité, voiture en difficulté) : 2 s perdues…
    in_trouble_ratio: float = 0.3    # … ou vitesse tombée sous 30 % de son habitude (même seuil, décision du 21/12)
    close_finish_s: float = 1.0
    last_lap_bonus: int = 15
    approach_extra_s: float = 12.0   # un dépassement subi ou une défense commence au plus 12 s plus tôt…
    approach_gap_s: float = 1.5      # … dès que la voiture revient à moins de 1,5 s, pour voir l'approche (et mon erreur)
    damage_window_s: float = 20.0    # rythme mesuré pendant 20 s après un incident…
    damage_ratio: float = 0.93       # … sous 93 % de la normale = voiture abîmée (choc avec dégâts)
    pace_before_s: float = 10.0      # rythme mesuré pendant les 10 s avant une faute : la référence des dégâts
    # Ma réaction à l'incident d'une autre voiture (règle 1, conception du 20/12) : à régler sur de vraies courses
    reaction_window_s: float = 4.0   # mesurée jusqu'à 4 s après être arrivé là où l'autre a perdu le contrôle, et jusqu'à le passer
    reaction_cost_s: float = 0.2     # réaction si j'y perds au moins 0,2 s face à mes autres tours…
    reaction_speed_drop: float = 0.1  # … ou si ma vitesse mini y tombe 10 points sous mon habitude
    reaction_steer_deg: float = 15.0  # télémétrie : coup de volant de plus de 15° hors de mon habitude…
    reaction_brake: float = 0.3      # … ou 30 % de frein en plus de mon habitude
    recovery_max_s: float = 10.0     # retour à un rythme normal (fin d'un incident) cherché au plus 10 s après
    pace_s: float = 1.0              # rythme pris ou retrouvé : au moins onset_ratio de la vitesse habituelle pendant 1 s
    pace_max_s: float = 20.0         # au départ : fautes cherchées dès le rythme pris, au plus tard 20 s après le départ
    side_by_side_m: float = 4.0      # côte à côte : ma voisine directe à moins d'une longueur (4 m en piste)…
    side_by_side_min_s: float = 0.5  # … pendant au moins 0,5 s…
    side_by_side_min_kmh: float = 40.0  # … quand je roule (pas deux voitures arrêtées ou au pas après un accrochage)
    clear_air_gap_s: float = 1.0     # tour à l'air libre : aucune voiture à moins de 1 s (décision du 20/12)
    pressure_gap_s: float = 1.0      # je mets la pression / je suis sous pression : voisine directe à moins de 1 s…
    pressure_share: float = 0.5      # … pendant au moins la moitié du tour (le tour porte la bande)
    contested_gap_s: float = 0.5     # attaque ou défense probable : voisine directe à moins de 0,5 s dans le virage…
    contested_loss_s: float = 0.1    # … et au moins 0,1 s perdue face à mon temps médian dans ce virage
    stands: StandSettings = field(default_factory=StandSettings)  # arrêts et action en sortie (iretro/stands.py)


@dataclass
class Event:
    """Un événement de ma course. `type`, `tags` et `details` portent les noms d'events.json, en
    anglais ; le montage les traduit dans les noms de moments.json (`highlights.legacy`).

    Les champs après `key_windows` n'existent que dans events.json (le montage ne les lit pas) :
    ma réaction à l'incident d'une autre voiture, l'événement qui a causé celui-ci (règle 2 : une
    conséquence se montre dans sa cause), les chiffres qui justifient ce jugement (`evidence`,
    clés anglaises, ajoutés aux `details` d'events.json) et d'où il vient."""
    type: str
    start_s: float
    end_s: float
    peak_s: float
    score: int
    lap: int | None = None
    opponent: int | None = None
    tags: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    position_before: int | None = None
    position_after: int | None = None
    key_windows: list[tuple[float, float]] = field(default_factory=list)  # passages les plus serrés d'une bataille
    my_reaction: str | None = None   # reaction.NONE, REACTION ou CONTACT ; None si aucun incident d'un autre
    cost_s: float | None = None      # temps que j'y perds face à mon rythme habituel à cet endroit
    caused_by: Event | None = field(default=None, repr=False, compare=False)
    evidence: dict = field(default_factory=dict)
    sources: list[str] = field(default_factory=lambda: ["replay"])
    iracing_type: str | None = None  # type de faute selon le verdict d'iRacing du tour (règle 3, `verdict.py`)
    corner: str | None = None        # virage de l'analyse de performance (« V4 »), pour une attaque ou une défense
    confidence: str = "measured"     # "measured", ou "probable" (attaque ou défense, déduites et non mesurées)
    children: list[Event] = field(default_factory=list, repr=False, compare=False)  # moments d'une bataille
    counted: bool | None = None      # dépassement fait ou subi qui compte comme tel (règles 2 et 5, `link_causes`)
    number: int | None = None        # rang dans le replay seul, dont vient l'`id` d'events.json (e07 : 7)
    # incident (le mien ou celui de l'adversaire) : de la perte de contrôle au retour à un rythme normal
    incident_window: tuple[float, float] | None = field(default=None, repr=False, compare=False)


# ---------------------------------------------------------------- contexte de course



@dataclass
class Race:
    start_s: float
    checkered_s: float | None
    finish_s: dict[int, float]  # passage sous le drapeau à damier, par voiture
    ref_lap_s: float
    laps: int | None
    standing: Standing = field(repr=False, compare=False)   # la place de chaque voiture, à tout instant

    def player_end(self, trace: Trace) -> float:
        return self.finish_s.get(trace.player, trace.t[-1])

    def racing(self, car: int, time_s: float) -> bool:
        return self.start_s <= time_s <= self.finish_s.get(car, float("inf"))


def find_start(trace: Trace) -> float:
    for k in range(1, len(trace)):
        if trace.state[k] == STATE_RACING and trace.state[k - 1] is not None and trace.state[k - 1] < STATE_RACING:
            return trace.t[k]
    # Sans SessionState : premier instant où ma voiture roule vraiment
    v = trace.speed(trace.player)
    normal = statistics.median([x for x in v if x and x > 0] or [0.01])
    for k, x in enumerate(v):
        if x is not None and x > 0.3 * normal:
            return trace.t[max(0, k - 1)]
    return trace.t[0]


def find_race(trace: Trace) -> Race:
    start = find_start(trace)
    laps = trace.lap_times(trace.player)
    clean = [lt for (_n, _a, _b, lt) in laps if _n > 1] or [lt for (*_x, lt) in laps]
    if clean:
        ref = statistics.median(clean)
    else:
        v = [x for x in trace.speed(trace.player) if x and x > 0]
        ref = 1.0 / statistics.median(v) if v else 90.0

    checkered = None
    for k in range(1, len(trace)):
        s = trace.state[k]
        if s is not None and s >= STATE_CHECKERED and (trace.state[k - 1] or 0) < STATE_CHECKERED:
            checkered = trace.t[k]
            break
    total_laps = None
    from_state = checkered is not None
    if checkered is None:
        # Sans SessionState : le leader a franchi la ligne pour la dernière fois
        best = max(trace.cars, key=lambda c: max(x for x in trace.dist[c] if x is not None))
        total_laps = int(max(x for x in trace.dist[best] if x is not None))
        checkered = trace.crossing_time(best, float(total_laps))
    finish = {}
    if checkered is not None:
        lead = best_car(trace, checkered)
        after = checkered
        if lead is not None:
            dl = trace.dist[lead][trace.index_at(checkered)]
            if dl is not None:
                # Course au nombre de tours : le damier sort quand le leader passe la
                # ligne, il finit à l'instant même. Course au temps : le damier sort à
                # la fin du temps, le premier finit au passage de ligne suivant.
                timed = trace.timed_race if from_state else False  # sans SessionState : déjà son passage final
                line = trace.crossing_time(lead, float(math.floor(dl)), after_s=checkered - 5.0)
                just_crossed = line is not None and checkered - line <= 3.0
                if timed is None:  # type de course inconnu : le leader vient-il de passer la ligne ?
                    timed = not just_crossed
                if timed:
                    # le vainqueur est le premier à passer cette ligne : pas forcément le leader au
                    # damier, qui peut être doublé ou abandonner dans le dernier tour
                    target = float(math.floor(dl)) + 1.0
                    arrivals = {c: ft for c in trace.cars
                                if (ft := trace.crossing_time(c, target, after_s=checkered - 1e-6)) is not None}
                    if arrivals:
                        lead = min(arrivals, key=arrivals.get)
                        finish[lead] = after = arrivals[lead]  # les autres finissent à leur passage suivant le sien
                else:
                    # son vrai passage : l'état de la session change un peu après
                    finish[lead] = after = line if just_crossed else checkered
            if total_laps is None:
                df = trace.dist[lead][trace.index_at(finish[lead])] if lead in finish else dl
                total_laps = round(df) if df is not None else None
        for c in trace.cars:
            if c == lead:
                continue
            k = max(0, bisect.bisect_right(trace.t, after) - 1)   # dernier échantillon avant l'arrivée du premier
            dk = next((trace.dist[c][j] for j in range(k, -1, -1) if trace.dist[c][j] is not None), None)
            if dk is None:
                continue
            target = float(int(dk) + 1) if dk != int(dk) else dk
            ft = trace.crossing_time(c, target, after_s=after - 1e-6)
            if ft is not None and ft < after - 1e-6:   # passée juste avant le premier : encore un tour
                ft = trace.crossing_time(c, target + 1.0, after_s=after)
            if ft is not None:
                finish[c] = ft
    return Race(start_s=start, checkered_s=checkered, finish_s=finish, ref_lap_s=ref, laps=total_laps,
                standing=Standing(trace.t, trace.dist, finish))


def best_car(trace: Trace, time_s: float) -> int | None:
    k = trace.index_at(time_s)
    cands = [c for c in trace.cars if trace.dist[c][k] is not None]
    return max(cands, key=lambda c: trace.dist[c][k]) if cands else None


# ---------------------------------------------------------------- outils


def runs(flags: list[bool], t: list[float], min_s: float = 0.0, tolerance_s: float = 0.0) -> list[tuple[int, int]]:
    """Plages d'indices consécutifs où flags est vrai (trous < tolerance_s comblés)."""
    out: list[list[int]] = []
    for k, f in enumerate(flags):
        if not f:
            continue
        if out and t[k] - t[out[-1][1]] <= max(tolerance_s, 1e-9) + (t[k] - t[k - 1] if k else 0):
            out[-1][1] = k
        else:
            out.append([k, k])
    return [(a, b) for a, b in out if t[b] - t[a] >= min_s]


def gap_s(trace: Trace, race: Race, car: int, k: int) -> float | None:
    """Écart au chrono en secondes (`gaps.chrono_gap`), positif si car est devant moi (même tour de course)."""
    a, b = trace.dist[car][k], trace.dist[trace.player][k]
    if a is None or b is None:
        return None
    lead, d_lead, d_follow = (car, a, b) if a >= b else (trace.player, b, a)
    g = chrono_gap(trace.t[k], d_lead, d_follow, race.ref_lap_s, trace.reach(lead).time_at)
    return g if a >= b else -g


def physical_gap_s(trace: Trace, race: Race, car: int, k: int) -> float | None:
    """Écart physique en piste (tours d'avance ignorés), positif si car est devant."""
    a, b = trace.dist[car][k], trace.dist[trace.player][k]
    if a is None or b is None:
        return None
    rel = (a - b) % 1.0
    if rel > 0.5:
        rel -= 1.0
    return rel * race.ref_lap_s


def lap_of(trace: Trace, k: int) -> int | None:
    d = trace.dist[trace.player][k]
    return int(d) + 1 if d is not None and d >= 0 else (1 if d is not None else None)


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


def anomalies(trace: Trace, race: Race, car: int, s: Settings) -> list[dict]:
    """Ralentissements anormaux et sorties de piste d'une voiture, fusionnés. Cherchés dès que la
    voiture a pris son rythme après le départ (décision du 21/12, écart N°13), au plus tard
    pace_max_s après : la lente montée en vitesse d'un départ arrêté n'est pas un ralentissement, mais
    un accrochage au premier virage en est un."""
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
    spans = runs(slow, t, s.slow_min_s) + runs(off, t, s.offtrack_min_s)
    spans.sort()
    merged: list[list[int]] = []
    for a, b in spans:
        if merged and t[a] - t[merged[-1][1]] <= s.incident_merge_s:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out = []
    for a, b in merged:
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
            "off_track": any(off[a:b + 1]), "slow": any(slow[a:b + 1]),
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
        stop = min(t[inc["b"]] + 1.0 + s.damage_window_s, out[i + 1]["start"] if i + 1 < len(out) else end)
        median, lost_after = median_ratio(inc["b"] + 1, t[inc["b"]] + 1.0, stop)
        inc["pace_after"] = round(median, 2) if median is not None else None
        inc["damage"] = median is not None and median / min(1.0, before or 1.0) < s.damage_ratio
        inc["time_lost_after_s"] = round(lost_after, 1) if inc["damage"] else 0.0
    return out


# ---------------------------------------------------------------- détecteurs


def detect_start(trace: Trace, race: Race, s: Settings) -> list[Event]:
    me = trace.player
    k0 = trace.index_at(race.start_s)
    end = race.start_s + 25.0
    lap1 = trace.crossing_time(me, 1.0, after_s=race.start_s)
    if lap1 is not None:
        # jusqu'au premier tiers du premier tour, entre 25 et 40 s
        third = trace.crossing_time(me, 0.35, after_s=race.start_s)
        if third is not None:
            end = min(max(end, third), race.start_s + 40.0)
    grid = race.standing.position(me, k0)
    after = race.standing.position(me, trace.index_at(lap1)) if lap1 else None
    m = Event("start", race.start_s - 5.0, end, race.start_s, 90, lap=1,
               position_before=grid, position_after=after)
    if grid and after:
        m.details["places_first_lap"] = grid - after
        m.score = min(100, 90 + max(0, grid - after) * 2)
    return [m]


def detect_overtakes(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]],
                     channels: dict | None = None) -> list[Event]:
    me, t = trace.player, trace.t
    out = []
    mine = [w for _k0, w in fault_windows(trace, s, incidents.get(me, []))]
    for c in trace.cars:
        if c == me:
            continue
        side = None      # +1 : c devant moi, -1 : c derrière (côté confirmé)
        cand = None      # (indice du croisement, nouveau côté)
        for k in range(len(t)):
            g = gap_s(trace, race, c, k)
            if g is None or abs(g) > race.ref_lap_s / 2:
                cand = None
                continue
            cur = 1 if g > 0 else -1
            if side is None:
                side = cur
                continue
            if cur == side:
                cand = None
                continue
            if cand is None or cand[1] != cur:
                cand = (k, cur)
            if t[k] - t[cand[0]] < s.confirm_pass_s:
                continue
            kc = cand[0]
            side, cand = cur, None
            m = _overtake(trace, race, s, c, kc, gained=(cur == -1), incidents=incidents, mine=mine,
                          channels=channels)
            if m:
                out.append(m)
    return out


def _overtake(trace: Trace, race: Race, s: Settings, c: int, kc: int, gained: bool, incidents,
              mine: list[tuple[float, float]], channels: dict | None = None) -> Event | None:
    me, t = trace.player, trace.t
    tc = t[kc]
    if not (race.racing(me, tc) and race.racing(c, tc)):
        return None
    # Au moins une des deux voitures au stand autour du croisement : ce n'est pas un dépassement en piste
    k_lo, k_hi = trace.index_at(tc - 5), trace.index_at(tc + 5)
    if any(trace.pit[me][k] or trace.pit[c][k] for k in range(k_lo, k_hi + 1)):
        return None
    # Croisement brutal (téléportation, voiture retirée) : écart trop grand juste avant ou après
    for k in (trace.index_at(tc - 1), trace.index_at(tc + 1)):
        g = gap_s(trace, race, c, k)
        if g is None or abs(g) > s.pass_max_gap_s:
            return None
    typ = "overtake" if gained else "overtaken"
    score = 80 if gained else 70
    tags = []
    if gained:   # elle est en perdition (`in_trouble`) quand je la passe, ou l'était à 4 s ou moins
        trouble = next((a for a in incidents.get(c, []) if a["start"] - 4 <= tc <= a["end"] + 4 and in_trouble(a, s)),
                       None)
    else:        # pendant ma faute : de 1 s avant ma perte de contrôle à mon retour au rythme (écart N°15)
        trouble = next((w for w in mine if w[0] - 1.0 <= tc <= w[1]), None)
    if trouble is not None:
        tags.append("opponent_in_trouble" if gained else "during_my_incident")
        score -= 20
    before = race.standing.position(me, trace.index_at(tc - 3))
    after = race.standing.position(me, trace.index_at(tc + 3))
    start = tc - 8
    # dépassé sans être pris dans mon propre incident : une défense, dont on veut voir l'approche
    if not gained and "during_my_incident" not in tags:
        start = min(start, approach_start(trace, race, s, c, start) - 1.0)
    e = Event(typ, start, tc + 4, tc, score, lap=lap_of(trace, kc), opponent=c,
              tags=tags, position_before=before, position_after=after)
    if gained and trouble is not None:
        # je passe une voiture en perdition : ma réaction à son incident (règle 1), seulement s'il a
        # commencé devant moi, avant que je la passe (sinon il n'y avait rien à éviter)
        window = incident_window(trace, c, trouble, s)
        g = physical_gap_s(trace, race, c, trace.index_at(window[0]))
        if window[0] < tc and g is not None and g > 0:
            e.incident_window = window
            _react(e, my_reaction(trace, race, s, incidents, c, window, g, channels))
    return e


def approach_start(trace: Trace, race: Race, s: Settings, car: int, time_s: float) -> float:
    """Début de l'approche d'une voiture qui revient sur moi par derrière.

    En remontant le temps depuis time_s, tant que la voiture est derrière moi à
    moins de approach_gap_s, au plus approach_extra_s plus tôt : on voit d'où vient
    son élan (mon erreur dans le virage d'avant, par exemple)."""
    k = trace.index_at(time_s)
    k_min = trace.index_at(max(race.start_s, time_s - s.approach_extra_s))
    first = k + 1
    while k >= k_min:
        g = gap_s(trace, race, car, k)
        if g is None or not -s.approach_gap_s <= g < 0:
            break
        first = k
        k -= 1
    return min(time_s, trace.t[first]) if first < len(trace.t) else time_s


def neighbour_gaps(trace: Trace, race: Race, start_s: float) -> dict[int, list[float | None]]:
    """Écart avec chaque voiture, gardé seulement quand elle est ma voisine directe.

    À chaque instant, seules la voiture juste devant moi et celle juste
    derrière (dans l'ordre de la course, au même tour ou non) gardent leur
    écart ; les autres valent None. Dans un peloton, la voiture deux places
    devant peut être à moins de 1 s sans que je lutte avec elle : je suis en
    bataille avec la voiture qui me précède ou me suit, pas avec tout le train
    (spec de l'appli, Vocabulaire de la course : pression, bataille)."""
    me, t = trace.player, trace.t
    out: dict[int, list[float | None]] = {c: [None] * len(t) for c in trace.cars if c != me}
    for k in range(len(t)):
        if t[k] < start_s or not trace.on_track(me, k) or not race.racing(me, t[k]):
            continue
        ahead: tuple[int, float] | None = None
        behind: tuple[int, float] | None = None
        for c in out:
            if not trace.on_track(c, k) or not race.racing(c, t[k]):
                continue
            g = gap_s(trace, race, c, k)
            if g is None:
                continue
            if g >= 0 and (ahead is None or g < ahead[1]):
                ahead = (c, g)
            elif g < 0 and (behind is None or g > behind[1]):
                behind = (c, g)
        for n in (ahead, behind):
            if n is not None:
                out[n[0]][k] = n[1]
    return out


def detect_battles(trace: Trace, race: Race, s: Settings,
                   near: dict[int, list[float | None]] | None = None) -> list[Event]:
    me, t = trace.player, trace.t
    out = []
    near = near if near is not None else neighbour_gaps(trace, race, race.start_s + 5)
    for c, gaps in near.items():
        flags = [g is not None and abs(g) <= s.battle_gap_s for g in gaps]
        for a, b in runs(flags, t, s.battle_min_s, s.battle_tolerance_s):
            seg = [(k, gaps[k]) for k in range(a, b + 1) if gaps[k] is not None]
            if not seg:
                continue
            kmin, gmin = min(seg, key=lambda x: abs(x[1]))
            swaps = sum(1 for (_, g1), (_, g2) in zip(seg, seg[1:]) if (g1 > 0) != (g2 > 0))
            dur = t[b] - t[a]
            role = "attack" if seg[0][1] > 0 else "defense"  # selon qui était devant au début
            score = int(45 + min(20, dur / 6) + max(0.0, 1 - abs(gmin)) * 15 + min(10, swaps * 3))
            close = runs([g is not None and abs(g) <= s.close_gap_s for g in gaps[a:b + 1]], t[a:b + 1], 1.0, 1.0)
            keys = [(t[a + i], t[a + j]) for i, j in close]
            start = t[a] - 3
            if role == "defense":
                start = min(start, approach_start(trace, race, s, c, start) - 1.0)
            m = Event("battle", start, t[b] + 3, t[kmin], score, lap=lap_of(trace, kmin), opponent=c,
                      tags=[role],
                       details={"duration_s": round(dur, 1), "min_gap_s": round(abs(gmin), 2),
                                "position_changes": swaps, "role": role},
                       position_before=race.standing.position(me, a), position_after=race.standing.position(me, b),
                       key_windows=keys)
            out.append(m)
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


def apart_m(trace: Trace, race: Race, car: int, k: int) -> float | None:
    """Distance en piste entre ma voiture et `car`, en mètres (tours d'avance ignorés), positive si elle
    est devant. Sans longueur de circuit dans le replay : au rythme moyen de FALLBACK_SPEED_MS."""
    g = physical_gap_s(trace, race, car, k)
    if g is None:
        return None
    return g * (trace.lap_length_m / race.ref_lap_s if trace.lap_length_m else FALLBACK_SPEED_MS)


def contact_car(trace: Trace, race: Race, s: Settings, onset: int) -> int | None:
    """Voiture avec laquelle j'ai probablement eu un contact quand j'ai perdu le contrôle.

    Le replay ne montre aucun choc (positions quatre fois par seconde) : le contact se déduit de ce
    qu'il exige. Deux voitures ne se touchent que si elles se chevauchent en longueur, à moins de
    contact_length_m l'une de l'autre. Regardé de 1 s avant ma perte de contrôle (onset) à 0,3 s
    après : une voiture qui me rattrape ensuite en est la conséquence, pas la cause. Et une voiture
    que je croise sans que l'écart ralentisse (elle est arrêtée ou presque, le chevauchement dure
    moins de contact_pass_s) n'a pas été touchée : un choc à cette vitesse relative nous freinerait
    l'un par l'autre. À n'appeler que pour une faute où je perds vraiment de la vitesse.

    Limites : un choc léger, sans vrai ralentissement, ou un choc qui suit un long freinage n'est pas
    vu comme un contact : les chercher ramènerait les faux contacts mesurés (courses 1, 3, 4 et 7). Et
    des roues dehors à côté d'une voiture, suivies à moins de 3 s d'une faute seul, passent pour un
    contact : chercher seulement autour du ralentissement manquerait un vrai (course 3, tour 4)."""
    me, t = trace.player, trace.t
    t0 = t[onset]
    best_car, best = None, s.contact_length_m
    for c in trace.cars:
        if c == me:
            continue
        seen = [(t[k], d) for k in range(trace.index_at(t0 - 1.0), len(t)) if t[k] <= t0 + 0.6
                and (d := apart_m(trace, race, c, k)) is not None]
        inside = [i for i, (tk, _) in enumerate(seen) if tk <= t0 + 0.3]
        if not inside:
            continue
        i = min(inside, key=lambda i: abs(seen[i][1]))
        near = abs(seen[i][1])
        # l'écart juste après : s'il ne défile plus, nous nous sommes arrêtés l'un contre l'autre
        a, b = seen[i], seen[min(len(seen) - 1, i + 1)]
        closing = abs(b[1] - a[1]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
        if closing * s.contact_pass_s > 2 * s.contact_length_m:
            continue   # croisée trop vite pour s'être touchés (au-dessous, un relevé tombe toujours dans le chevauchement)
        if near <= best:
            best_car, best = c, near
    return best_car


def follows_damage(prev: Event, m: Event, ref_lap_s: float, s: Settings) -> bool:
    """Ma faute `m` est la suite des dégâts de ma faute précédente `prev` (décision du 21/12) : à au
    plus 1,5 tour de référence, la voiture encore lente juste avant (sous `damage_ratio` de son
    rythme habituel ; rythme inconnu : encore lente), et sans autre cause visible (un nouveau contact
    avec une voiture a sa propre cause)."""
    before = m.details.get("pace_before_pct")
    return ("damage" in prev.tags and "probable_contact" not in m.tags
            and m.peak_s - prev.peak_s <= ref_lap_s * 1.5
            and (before is None or before < s.damage_ratio * 100))


def detect_my_incidents(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]]) -> list[Event]:
    """Mes erreurs, sorties de piste et incidents (vocabulaire validé le 20/12).

    Erreur = je perds du temps seul sur la piste ; sortie de piste = roues dehors ;
    incident = contact, dégâts ou perte de contrôle. Un tête-à-queue (vitesse sous spin_ratio) est
    toujours un incident pour le replay, avec l'étiquette « lost_control », même sans verdict
    d'iRacing (décision du 21/12, écart N°5) ; quand le verdict du tour existe, il reste prioritaire
    (`verdict.qualify_faults`). Le moment commence quand je perds le contrôle, pas quand je suis déjà
    arrêté. Les dégâts sont notés aussi après un contact (écart N°19) : la faute qui suit en est la
    suite."""
    me, t = trace.player, trace.t
    out = []
    for inc, (k0, window) in zip(incidents.get(me, []), fault_windows(trace, s, incidents.get(me, []))):
        b = inc["b"]
        t0 = t[k0]
        lost = inc["time_lost_s"]
        # des roues dehors sans perte de vitesse ne disent rien d'un choc : il faut un vrai ralentissement
        opp = contact_car(trace, race, s, k0) if inc["slow"] or inc.get("damage") else None
        spin = inc["min_speed_ratio"] < s.spin_ratio
        big = lost >= 3 or spin
        if inc.get("damage"):  # choc qui abîme la voiture, même s'il coûte peu sur le moment
            typ, score = "incident", int(min(95, 80 + (lost + inc["time_lost_after_s"]) * 2))
        elif big:
            typ = "incident" if opp is not None or spin else ("off_track" if inc["off_track"] else "mistake")
            score = int(min(95, 75 + lost * 2))
        elif inc["off_track"]:
            typ, score = "off_track", int(min(70, 45 + lost * 5))
        else:
            typ, score = "mistake", int(min(65, 40 + lost * 5))
        if opp is not None:   # un contact probable n'est jamais une erreur ni une sortie de piste seule
            typ = "incident"
        tags = []
        if opp is not None:
            tags.append("probable_contact")
        if inc.get("damage"):
            tags.append("damage")
        if spin and opp is None:
            tags.append("lost_control")
        # Contact avec une voiture qui avait perdu le contrôle avant moi : l'incident est né du sien (règle 1)
        born = opp is not None and any(loss_of_control_onset(trace, opp, x, s) < k0 and x["end"] >= t0 - 1.0
                                       for x in incidents.get(opp, []))
        out.append(Event(typ, t0 - 6, t[b] + 5, t0, score, lap=lap_of(trace, k0), opponent=opp,
                         tags=tags, my_reaction=reaction.CONTACT if born else None,
                         incident_window=window,
                          details={"time_lost_s": lost, "min_speed_pct": int(inc["min_speed_ratio"] * 100),
                                   "off_track": inc["off_track"],
                                   "pace_after_pct": None if inc.get("pace_after") is None else int(inc["pace_after"] * 100),
                                   "pace_before_pct": None if inc.get("pace_before") is None else round(inc["pace_before"] * 100),
                                   "time_lost_after_s": inc.get("time_lost_after_s", 0.0)},
                          position_before=race.standing.position(me, trace.index_at(t0 - 2)),
                          position_after=race.standing.position(me, trace.index_at(t[b] + 4))))
    # Un incident qui survient alors que la voiture est déjà abîmée en est la suite
    for prev, m in zip(out, out[1:]):
        if follows_damage(prev, m, race.ref_lap_s, s):
            m.tags.append("after_damage")
            if m.type in ("mistake", "off_track") and m.score >= 75:  # la roue abîmée lâche : dégâts, donc incident
                m.type = "incident"
            if m.type == "incident" and "lost_control" in m.tags:   # sa cause est connue : les dégâts
                m.tags.remove("lost_control")
            m.details["damage_lap"] = prev.lap
            prev.details["failure_after_s"] = round(m.peak_s - prev.peak_s, 1)
    # Marqueurs d'incident du replay sans voiture connue : ils confirment un incident détecté
    for m in out:
        if any(car is None and m.start_s <= mt <= m.end_s for mt, car in trace.markers):
            m.tags.append("replay_marker")
            m.score = min(100, m.score + 5)
    # Compteur d'incidents (données en direct uniquement) et marqueurs du replay
    covered = [(m.start_s, m.end_s) for m in out]
    extra = []
    prev = None
    for k, n in enumerate(trace.incident_count):
        if n is not None and prev is not None and n > prev:
            extra.append((t[k], {"incident_points": n - prev}))
        if n is not None:
            prev = n
    for mt, car in trace.markers:
        if car == me:
            extra.append((mt, {"replay_marker": True}))
    for tt, det in extra:
        if not race.racing(me, tt) or any(a <= tt <= b for a, b in covered):
            continue
        k = trace.index_at(tt)
        out.append(Event("incident", tt - 6, tt + 6, tt, 65, lap=lap_of(trace, k),
                          details=det))
        covered.append((tt - 6, tt + 6))
    return out


def my_reaction(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]], car: int,
                window: tuple[float, float], gap: float, channels: dict | None) -> reaction.Reaction:
    """Ce que j'ai fait face à l'incident de `car` (`window` : de sa perte de contrôle à son retour au
    rythme), `gap` secondes devant moi : mesuré jusqu'à reaction_window_s après être arrivé là où elle a
    perdu le contrôle, et au moins jusqu'à ce que je la passe. Elle roule encore après l'avoir perdu :
    je peux ne la rejoindre, et ne freiner, que plus loin."""
    me = trace.player
    excluded = [(x["start"] - 2.0, x["end"] + 2.0) for x in incidents.get(me, [])]
    until = window[0] + max(0.0, gap) + s.reaction_window_s
    passed = passing_s(trace, race, car, window)
    if passed is not None:
        until = max(until, passed)
    return reaction.measure(trace, me, window[0], until, excluded, race.player_end(trace), s, channels)


def passing_s(trace: Trace, race: Race, car: int, window: tuple[float, float]) -> float | None:
    """Instant où je passe une voiture pendant son incident (`window`), tours d'avance ignorés ; None
    si elle repart devant moi."""
    ahead = False
    for k in range(trace.index_at(window[0]), trace.index_at(window[1]) + 1):
        g = physical_gap_s(trace, race, car, k)
        if g is None:
            continue
        if ahead and -race.ref_lap_s / 4 < g <= 0:   # pas le demi-tour d'écart, où le signe s'inverse aussi
            return trace.t[k]
        ahead = g > 0
    return None


def _react(e: Event, r: reaction.Reaction) -> None:
    e.my_reaction, e.cost_s, e.evidence, e.sources = r.my_reaction, r.cost_s, r.evidence, r.sources


def detect_avoided(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]],
                   channels: dict | None = None) -> list[Event]:
    """Incident d'une voiture jusqu'à avoided_max_gap_s devant moi, où je ne suis pas pris, vu à sa perte
    de vitesse. Un marqueur du replay seul n'en crée pas : il double un incident déjà vu, ou ne coûte
    presque rien à cette voiture (mesuré le 22/12). Ma
    réaction y est mesurée (règle 1) : sans réaction, events.json l'écrit `nearby_incident`."""
    me, t = trace.player, trace.t
    mine = incidents.get(me, [])
    out = []
    for c in trace.cars:
        if c == me:
            continue
        for inc in incidents.get(c, []):
            if not in_trouble(inc, s):
                continue
            k = inc["a"]
            g = physical_gap_s(trace, race, c, k)
            if g is None or not (0 < g <= s.avoided_max_gap_s) or not race.racing(me, t[k]):
                continue
            if any(m["start"] - 2 <= t[k] <= m["end"] + 2 or t[k] <= m["start"] <= t[k] + 8 for m in mine):
                continue  # j'ai été pris dedans : déjà couvert par mon propre incident
            score = int(55 + (s.avoided_max_gap_s - g) * 8)
            window = incident_window(trace, c, inc, s)
            e = Event("avoidance", t[k] - 4, t[k] + 8, t[k], score, lap=lap_of(trace, k), opponent=c,
                      details={"gap_s": round(g, 2), "opponent_time_lost_s": inc["time_lost_s"]},
                      incident_window=window)
            _react(e, my_reaction(trace, race, s, incidents, c, window, g, channels))
            out.append(e)
    return out


def detect_finish(trace: Trace, race: Race, s: Settings) -> list[Event]:
    me = trace.player
    tf = race.finish_s.get(me)
    if tf is None:
        return []
    kf = trace.index_at(tf)
    line = round(trace.dist[me][kf]) if trace.dist[me][kf] is not None else None
    if line is None:
        return []
    best = None
    for c in trace.cars:
        if c == me:
            continue
        tc = trace.crossing_time(c, float(line), after_s=tf - 30)
        if tc is None or abs(tc - tf) > s.close_finish_s:
            continue
        if best is None or abs(tc - tf) < abs(best[1] - tf):
            best = (c, tc)
    if best is None:
        return []
    c, tc = best
    gap = abs(tc - tf)
    m = Event("close_finish", tf - 10, tf + 5, tf, int(85 + (s.close_finish_s - gap) * 15), lap=line,
              opponent=c,
               details={"gap_s": round(gap, 3), "ahead": tc > tf},
               position_after=race.standing.position(me, trace.index_at(tf + 1)))
    return [m]


def detect_pit_exits(trace: Trace, race: Race, s: Settings, stops: list[dict]) -> list[Event]:
    """Arrêts aux stands : exclus des moments forts, sauf s'il se passe quelque
    chose à la sortie (spec). Une voiture du même tour à moins de 1 s de moi
    après mon retour en piste, ou un adversaire qui ressort de son arrêt juste
    devant ou derrière moi. Les places gagnées ou perdues par l'arrêt sont
    dans les détails ; tous les arrêts, avec ou sans action, sont dans
    « pit_stops » de la sortie."""
    me = trace.player
    out: list[Event] = []
    mine = [st for st in stops if st["car_idx"] == me]
    for st in stops:
        act = st["exit_action"]
        if act is None:
            continue
        own = st["car_idx"] == me
        opp = act["car_idx"]
        if not own and any(m["exit_action"] and m["exit_action"]["car_idx"] == opp
                           and abs(m["exit_s"] - st["exit_s"]) < s.stands.window_s for m in mine):
            continue  # nous sommes ressortis ensemble : déjà couvert par mon propre arrêt
        t_exit = st["exit_s"]
        score = 50 + int(max(0.0, 1 - act["gap_min_s"]) * 15) + int(min(10, act["close_s"] / 3))
        if act["exchange"] == "gagne":
            score += 15
        elif act["exchange"] == "perdu":
            score += 10
        defending = not act["ahead_at_exit"]  # l'adversaire est derrière moi au retour en piste
        start = t_exit - 6.0 if own else act["start_s"] - 6.0
        end = max(act["end_s"], act["peak_s"]) + 4.0
        tags = ["my_stop" if own else "opponent_stop", "defense" if defending else "attack"]
        details = {"gap_at_exit_s": act["gap_at_exit_s"], "min_gap_s": act["gap_min_s"], "close_s": act["close_s"],
                   "exchange": EXCHANGE.get(act["exchange"], act["exchange"]), "stop_s": st["duration_s"], "pit_entry_s": st["entry_s"],
                   "pit_exit_s": t_exit}
        if own:
            details["places_from_stop"] = st["places"]
        k_peak = trace.index_at(act["peak_s"])
        out.append(Event("pit_exit", start, end, act["peak_s"], min(90, score), lap=lap_of(trace, k_peak),
                         opponent=opp, tags=tags, details=details,
                          position_before=st["position_before"] if own else race.standing.position(me, trace.index_at(act["start_s"])),
                          position_after=race.standing.position(me, trace.index_at(end))))
    return out


# ---------------------------------------------------------------- assemblage


def apply_last_lap(trace: Trace, race: Race, s: Settings, moments: list[Event]) -> None:
    tf = race.finish_s.get(trace.player)
    if tf is None:
        return
    line = trace.dist[trace.player][trace.index_at(tf)]
    lap_start = trace.crossing_time(trace.player, float(round(line) - 1)) if line is not None else None
    if lap_start is None:
        return
    for m in moments:
        if m.type in ("battle", "overtake", "overtaken", "incident", "off_track", "mistake") \
                and m.end_s >= lap_start and m.peak_s <= tf + 1:
            m.tags.append("last_lap")
            m.score = min(100, m.score + s.last_lap_bonus)


# ---------------------------------------------------------------- assemblage


@dataclass
class Detection:
    """Ce que la détection tire d'une trace : le contexte de la course, mes événements (triés par
    début, le plus important d'abord à égalité) et tous les arrêts aux stands de la course."""
    race: Race
    events: list[Event]
    pit_stops: list[dict]
    used_verdict: bool = False   # le verdict d'iRacing a qualifié mes fautes
    moments: list[Event] = field(default_factory=list)   # attaque, défense, côte à côte : pas pour le montage
    laps: list[dict] = field(default_factory=list)      # mes tours : pression, part gênée, air libre (`laps.py`)


def racing_gaps(trace: Trace, race: Race) -> NeighbourGaps:
    """Écart au chrono avec ma voisine directe devant et derrière, à chaque échantillon : les autres
    voitures seulement quand elles sont en piste et en course (comme `neighbour_gaps`) ; une voiture
    qui entre au stand ou a fini n'est ni attaquée, ni défendue, ni ne met la pression."""
    me, t = trace.player, trace.t
    racing = {c: [d if c == me or (d is not None and trace.on_track(c, k) and race.racing(c, t[k])) else None
                  for k, d in enumerate(trace.dist[c])] for c in trace.cars}
    return NeighbourGaps({"t": t, "voitures": {c: {"distance": racing[c]} for c in trace.cars}}, me, race.ref_lap_s)


def detect_contested(trace: Trace, race: Race, s: Settings, events: list[Event], analyse: dict | None,
                     gaps: NeighbourGaps | None = None) -> list[Event]:
    """Attaque et défense probables, virage par virage (règle 4 : par moment, pas par bataille).
    Règle de `gaps.contested_moments` (virage perdu d'au moins contested_loss_s face à mon temps
    médian, voiture à moins de contested_gap_s devant ou derrière), sur les virages de l'analyse de performance : sans
    analyse.json, aucune. Les virages expliqués par une de mes fautes ou un incident évité n'en sont pas."""
    if not analyse:
        return []
    me = trace.player
    gaps = gaps or racing_gaps(trace, race)
    # le temps perdu s'explique par une de mes fautes ou un incident évité (pas par un incident proche
    # sans réaction de ma part) ; tous les événements comptent, pas seulement ceux filmés (règle 6)
    explained = [(e.start_s, e.end_s) for e in events if e.type in MY_FAULTS or (
        e.type == "avoidance" and e.my_reaction != reaction.NONE)]
    out = []
    for m in contested_moments(analyse, gaps, s.contested_gap_s, s.contested_loss_s, explained):
        attack = m["close_car"] == "ahead"
        a, b = m["start_s"], m["end_s"]
        out.append(Event("attack" if attack else "defense", a, b, (a + b) / 2, int(min(70, 40 + m["cost_s"] * 100)),
                         lap=m["lap"], opponent=m["car_idx"], details={"gap_s": m["gap_s"]},
                         position_before=race.standing.position(me, trace.index_at(a)),
                         position_after=race.standing.position(me, trace.index_at(b)),
                         cost_s=m["cost_s"], corner=m["corner"], confidence="probable"))
    return out


def detect_side_by_side(trace: Trace, race: Race, s: Settings, near: dict[int, list[float | None]]) -> list[Event]:
    """Côte à côte : ma voisine directe à moins de side_by_side_m (une longueur : les voitures se
    chevauchent) pendant au moins side_by_side_min_s, à plus de side_by_side_min_kmh. En mètres et pas en
    secondes : 4 m font 0,1 s à 150 km/h, mais 0,24 s à 60 km/h (mesuré le 22/12). La caméra « Chase
    reculée » (`highlights.GapCameras`) garde son propre seuil au chrono (règle 5)."""
    me, t = trace.player, trace.t
    lap_m = trace.lap_length_m or race.ref_lap_s * FALLBACK_SPEED_MS
    rolling = [v is not None and v * lap_m * 3.6 >= s.side_by_side_min_kmh for v in trace.speed(me)]
    out = []
    for c, gaps in near.items():
        # au même tour de course : une voiture à un tour n'est pas côte à côte (comme l'écart au chrono)
        flags = [g is not None and rolling[k] and abs(trace.dist[c][k] - trace.dist[me][k]) * lap_m <= s.side_by_side_m
                 for k, g in enumerate(gaps)]
        for a, b in runs(flags, t, s.side_by_side_min_s, 0.3):
            seg = [abs(gaps[k]) for k in range(a, b + 1) if gaps[k] is not None]
            kmin = min((k for k in range(a, b + 1) if gaps[k] is not None), key=lambda k: abs(gaps[k]))
            out.append(Event("side_by_side", t[a], t[b], t[kmin], 50, lap=lap_of(trace, kmin), opponent=c,
                             details={"duration_s": round(t[b] - t[a], 1), "min_gap_s": round(min(seg), 2)},
                             position_before=race.standing.position(me, a), position_after=race.standing.position(me, b)))
    return out


def group_battles(events: list[Event], moments: list[Event]) -> None:
    """Règle 4 : une bataille regroupe les moments (attaque, défense, côte à côte) face au même
    pilote pendant qu'on reste à moins de 1 s ; son rôle vient de ses moments, pas de qui était devant
    au début."""
    for b in events:
        if b.type == "battle":
            b.children = [m for m in moments if m.opponent == b.opponent and b.start_s <= m.peak_s <= b.end_s]


def contact_confirmed(m: Event) -> bool:
    """Mon contact probable tient : vu dans le replay, et pas contredit par le verdict d'iRacing de
    son tour quand il existe (prioritaire : sans contact voiture noté, pas de contact)."""
    noted = m.evidence.get("iracing_events")
    return "probable_contact" in m.tags and (noted is None or "car_contact" in noted)


def link_causes(events: list[Event]) -> None:
    """Règle 2 : un changement de place causé par un incident n'est pas un dépassement, c'est sa
    conséquence. Une seule fenêtre, de la perte de contrôle au retour à un rythme normal :
    - je suis passé pendant mon erreur, ma sortie ou mon incident : causé par elle ; pendant que
      j'évite l'incident d'une autre voiture (réaction, ou réaction inconnue, écart N°20) : causé
      par l'incident évité ;
    - je passe la voiture que j'ai touchée : causé par mon contact, la place gagnée en fait partie
      (écart N°17) ;
    - je passe une voiture pendant son incident : causé par l'événement de son incident, quand il
      existe (incident évité ou incident proche) ;
    - un incident qui suit un choc avec dégâts est causé par ce choc (étiquette « after_damage »).
    Puis, pour chaque dépassement fait ou subi, s'il compte comme tel (`counted`)."""
    # mes fautes, et l'incident d'un autre où je l'ai touché (le contact en fait mon incident, règle 1)
    mine = [e for e in events if e.incident_window and (e.type in MY_FAULTS or (
        e.type == "avoidance" and e.my_reaction == reaction.CONTACT))]
    others = [e for e in events if e.type == "avoidance" and e.incident_window]
    for e in events:
        if e.type == "overtaken":
            e.caused_by = next((m for m in mine if m.incident_window[0] - 1.0 <= e.peak_s <= m.incident_window[1]), None)
            if e.caused_by is None:   # je lève ou je freine pour éviter un incident, une voiture me passe
                e.caused_by = next((m for m in others if m.my_reaction in (reaction.REACTION, None)
                                    and m.opponent != e.opponent
                                    and m.incident_window[0] - 1.0 <= e.peak_s <= m.incident_window[1] + 4.0), None)
        elif e.type == "overtake":
            # je la passe après l'avoir touchée : la place fait partie de mon contact, pas d'esquive
            e.caused_by = next((m for m in mine if m.opponent == e.opponent
                                and (contact_confirmed(m) or m.my_reaction == reaction.CONTACT)
                                and m.incident_window[0] - 1.0 <= e.peak_s <= m.incident_window[1] + 4.0), None)
            if e.caused_by is not None:
                e.my_reaction, e.cost_s = reaction.CONTACT, None
                e.evidence, e.sources = dict(e.caused_by.evidence), list(e.caused_by.sources)
                continue
            if not e.incident_window:
                continue
            e.caused_by = next((m for m in others if m.opponent == e.opponent
                                and m.incident_window[0] - 1.0 <= e.peak_s <= m.incident_window[1] + 4.0), None)
            if e.caused_by is not None:  # une seule mesure de ma réaction pour la scène : celle de son incident
                e.my_reaction, e.cost_s = e.caused_by.my_reaction, e.caused_by.cost_s
                e.evidence, e.sources = dict(e.caused_by.evidence), list(e.caused_by.sources)
    faults = [e for e in mine if e.type in MY_FAULTS]
    for prev, m in zip(faults, faults[1:]):
        if "after_damage" in m.tags and "damage" in prev.tags:
            m.caused_by = prev
    # Ce qui compte comme dépassement (« mes dépassements », « dépassé ») : ni une place perdue pendant
    # mon incident, ni une place gagnée sur une voiture déjà en perdition avant que je la passe, avec
    # ou sans réaction de ma part (décision de Quentin du 20/12 : sans réaction, ce n'est pas un
    # dépassement comme les autres ; la page qui le montre le dit en gris, avec le même symbole),
    # ni une place gagnée en la touchant. Sans événement cause (incident trop loin pour un incident
    # évité), le dépassement porte lui-même ma réaction. Une seule fenêtre autour de ma faute, celle
    # de `caused_by` (décision du 21/12, écart N°15).
    for e in events:
        if e.type == "overtaken":
            e.counted = e.caused_by is None
        elif e.type == "overtake":
            e.counted = e.caused_by is None and e.incident_window is None


def _identity(e: Event) -> tuple:
    """Le même événement d'une lecture de la scène à l'autre (`detect_events`)."""
    return e.type, e.opponent, e.peak_s


def detect_events(trace: Trace, settings: Settings | None = None, telemetry: dict | None = None,
                  iracing_laps: dict | None = None, analyse: dict | None = None) -> Detection:
    """Tous les événements de ma course. `telemetry` : les voies de telemetrie.json.gz
    (`channels`) quand un .ibt de la course existe ; elles précisent ma réaction. `iracing_laps` :
    le verdict d'iRacing tour par tour (iracing_laps.json), qui qualifie mes fautes. `analyse` :
    l'analyse de performance (analyse.json), dont les virages situent l'attaque et la défense.

    `events` : les événements que le montage connaît (`highlights` en fait ses moments forts) ;
    `moments` : les autres (attaque, défense, côte à côte), que seul events.json écrit."""
    s = settings or Settings()
    race = find_race(trace)
    me = trace.player
    incidents = {c: anomalies(trace, race, c, s) for c in trace.cars}
    near = neighbour_gaps(trace, race, race.start_s + 5)
    faults = detect_my_incidents(trace, race, s, incidents)
    stops = pit_stops(trace, lambda c, k: gap_s(trace, race, c, k), race.start_s, race.standing, s.stands)
    pit_exits = detect_pit_exits(trace, race, s, stops)
    others = (detect_start(trace, race, s) + detect_battles(trace, race, s, near) + detect_finish(trace, race, s)
              + pit_exits)

    def scene(faults: list[Event], incidents: dict[int, list[dict]]) -> list[Event]:
        passes = detect_overtakes(trace, race, s, incidents, telemetry)
        # Un dépassement déjà raconté par l'action en sortie de stand n'est pas répété
        passes = [e for e in passes if not any(p.opponent == e.opponent and p.details["exchange"]
                                               and p.start_s <= e.peak_s <= p.end_s for p in pit_exits)]
        avoided = detect_avoided(trace, race, s, incidents, telemetry)
        return sorted(others + passes + faults + avoided, key=lambda e: (e.start_s, -e.score))

    events = scene(faults, incidents)
    for i, e in enumerate(events):
        e.number = i + 1
    # Une faute sans coût ni note d'iRacing n'est pas un événement (écart N°22) : la scène se lit comme si
    # elle n'avait pas eu lieu. La numérotation reste celle du replay seul, avec un trou à sa place.
    added = len(events)
    costless = {id(e) for e in verdict.costless_faults(trace, faults, iracing_laps)}
    if costless:
        numbers = {_identity(e): e.number for e in events}
        own = [inc for inc, e in zip(incidents[me], faults) if id(e) not in costless]
        events = scene([e for e in faults if id(e) not in costless], {**incidents, me: own})
        for e in events:
            e.number = numbers.get(_identity(e))
            if e.number is None:   # un incident évité que ma faute cachait
                added += 1
                e.number = added
    apply_last_lap(trace, race, s, events)
    used_verdict = verdict.qualify_contacts(trace, events, iracing_laps)
    link_causes(events)
    used_verdict = verdict.qualify_faults(trace, events, iracing_laps) or used_verdict
    events.sort(key=lambda e: (e.start_s, -e.score))
    gaps = racing_gaps(trace, race)
    moments = detect_contested(trace, race, s, events, analyse, gaps) + detect_side_by_side(trace, race, s, near)
    moments.sort(key=lambda e: (e.start_s, -e.score))
    for i, e in enumerate(moments):   # après tous les numéros donnés, même celui d'une faute retirée
        e.number = added + i + 1
    group_battles(events, moments)
    laps = lap_view.laps_context(trace, race, gaps, s)
    return Detection(race=race, events=events, pit_stops=stops, used_verdict=used_verdict, moments=moments,
                     laps=laps)
