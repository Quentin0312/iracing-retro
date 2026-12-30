"""Batailles avec ma voisine directe, et leurs moments : attaque et défense probables virage par
virage, côte à côte (règle 4 : le rôle se dit par moment, pas par bataille).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import Trace
from . import reaction
from .event import Event
from .gaps import NeighbourGaps, contested_moments
from .neighbours import approach_start, lap_length_m, neighbour_gaps, racing_gaps
from .race import Race, lap_of, pit_times, runs
from .settings import Settings
from .track import usual_corner_times
from .verdict import MY_FAULTS


def _close(gaps: list[float | None], s: Settings) -> list[bool]:
    return [g is not None and abs(g) <= s.battle_gap_s for g in gaps]


def _windows(trace: Trace, gaps: list[float | None], s: Settings) -> list[tuple[int, int]]:
    """Les plages (indices) où je reste à moins de battle_gap_s de cette voisine pendant au moins battle_min_s."""
    return runs(_close(gaps, s), trace.t, s.battle_min_s, s.battle_tolerance_s)


def _battle(trace: Trace, race: Race, s: Settings, c: int, gaps: list[float | None], a: int, b: int) -> Event:
    """La bataille avec la voiture c, de l'échantillon a à l'échantillon b."""
    me, t = trace.player, trace.t
    seg = [(k, gaps[k]) for k in range(a, b + 1) if gaps[k] is not None]
    kmin, gmin = min(seg, key=lambda x: abs(x[1]))
    swaps = sum(1 for (_, g1), (_, g2) in zip(seg, seg[1:]) if (g1 > 0) != (g2 > 0))
    dur = t[b] - t[a]
    role = "attack" if seg[0][1] > 0 else "defense"  # selon qui était devant au début
    score = int(45 + min(20, dur / 6) + max(0.0, 1 - abs(gmin)) * 15 + min(10, swaps * 3))
    close = runs([g is not None and abs(g) <= s.close_gap_s for g in gaps[a:b + 1]], t[a:b + 1], 1.0, 1.0)
    start = t[a] - 3
    if role == "defense":
        start = min(start, approach_start(trace, race, s, c, start) - 1.0)
    return Event("battle", start, t[b] + 3, t[kmin], score, lap=lap_of(trace, kmin), opponent=c,
                 tags=[role],
                 details={"duration_s": round(dur, 1), "min_gap_s": round(abs(gmin), 2),
                          "position_changes": swaps, "role": role},
                 position_before=race.standing.position(me, a), position_after=race.standing.position(me, b),
                 key_windows=[(t[a + i], t[a + j]) for i, j in close])


def detect_battles(trace: Trace, race: Race, s: Settings,
                   near: dict[int, list[float | None]] | None = None) -> list[Event]:
    """Mes batailles, avant que `join_battles` réunisse celles que l'écart a coupées en deux."""
    near = near if near is not None else neighbour_gaps(trace, race, race.start_s + 5)
    return [_battle(trace, race, s, c, gaps, a, b) for c, gaps in near.items() for a, b in _windows(trace, gaps, s)]


def join_battles(trace: Trace, race: Race, s: Settings, near: dict[int, list[float | None]],
                 events: list[Event]) -> list[Event]:
    """Les mêmes événements, deux batailles face au même pilote réunies en une quand l'écart n'a jamais
    dépassé le seuil plus de battle_join_s d'affilée entre elles : il a un peu dépassé la seconde (1,1 s
    pendant 7 s, Oulton Park), ou une autre voiture s'est glissée entre nous. Chaque morceau tient déjà
    seul (battle_min_s) : réunir n'invente aucune bataille.

    Après la numérotation : la bataille réunie garde le numéro de son premier morceau et ceux des autres
    restent libres, pour que les autres événements gardent leur `id`."""
    out = list(events)
    for c, gaps in near.items():
        # plages où l'écart ne reste jamais plus de battle_join_s au-delà du seuil : un retour trop bref pour
        # être une bataille relie aussi les deux morceaux qui l'entourent
        links = runs(_close(gaps, s), trace.t, 0.0, s.battle_join_s)
        windows = _windows(trace, gaps, s)
        groups = [[(a, b) for a, b in windows if first <= a and b <= last] for first, last in links]
        for g in (g for g in groups if len(g) > 1):
            ends = {trace.t[b] + 3 for _, b in g}
            pieces = sorted((e for e in out if e.type == "battle" and e.opponent == c and e.end_s in ends),
                            key=lambda e: e.end_s)
            whole = _battle(trace, race, s, c, gaps, g[0][0], g[-1][1])
            whole.number = pieces[0].number
            whole.pieces = [(e.start_s, e.end_s, e.peak_s) for e in pieces]
            out = [e for e in out if not any(e is p for p in pieces)] + [whole]
    return sorted(out, key=lambda e: (e.start_s, -e.score))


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
    # d'un choc qui ne m'a pas ralenti, seul le virage du choc est expliqué
    explained = [e.incident_window if e.bare_shock else (e.start_s, e.end_s) for e in events if e.type in MY_FAULTS or (
        e.type == "avoidance" and e.my_reaction != reaction.NONE)]
    explained += pit_times(trace, me, s.pit_margin_s)   # je freine pour mon arrêt, ou j'en repars
    out = []
    usual = usual_corner_times(analyse, trace.track)
    for m in contested_moments(analyse, usual, gaps, s.contested_gap_s, s.contested_loss_s, explained):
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
    lap_m = lap_length_m(trace, race)
    # sans vitesse, ma voiture est perdue de vue un instant : elle roulait (`Trace.path`)
    rolling = [v is None or v * lap_m * 3.6 >= s.side_by_side_min_kmh for v in trace.speed(me)]
    out = []
    for c, gaps in near.items():
        # au même tour de course : une voiture à un tour n'est pas côte à côte (comme l'écart au chrono)
        flags = [g is not None and rolling[k] and abs(trace.path(c)[k] - trace.path(me)[k]) * lap_m <= s.side_by_side_m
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
