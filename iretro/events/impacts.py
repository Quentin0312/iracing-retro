"""Ce qu'iRacing m'a compté, d'après ma télémétrie : mes contacts, et les points d'incident de mes autres fautes.

Le replay ne montre aucun choc : `faults.contact_car` déduit un contact d'une vraie perte de vitesse, et
un choc latéral qui ne ralentit pas la voiture lui échappe. Le compteur d'iRacing, gardé dans
telemetrie.json.gz (voie `incident_count`), donne ce choc à une demi-seconde près. Une sortie de piste
vaut 1 point, une perte de contrôle 2, un contact fort avec une voiture 4, et seul le plus grave d'un
enchaînement compte (docs/connaissances/regles-des-simulateurs.md) : une hausse de 3 (de 1 à 4) ou de 4
ne peut être qu'un contact. Une hausse de 2 est le plus souvent une perte de contrôle : seule, elle ne dit
rien. Suivie d'une autre dans le même enchaînement, si : iRacing a compté la perte de contrôle, puis le
choc fort qui la remplace (de 2 à 4 ; accident du Red Bull Ring, 24/12).

Les autres hausses sont celles de mes fautes, une par une (`count_points`) : elles disent ce qu'est chacune quand le
verdict d'iRacing manque (`verdict.py`).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
from typing import NamedTuple

from ..iracing_laps import SAME_INCIDENT_S, counted_rises, may_miss_incidents
from ..trace import Trace
from .event import Event
from .neighbours import apart_m
from .race import Race, lap_of
from .settings import Settings
from .verdict import MY_FAULTS


def shock_s(channels: dict, counted_s: float, s: Settings, since_s: float | None = None) -> float:
    """Instant du choc : la plus forte secousse (accélération latérale et en long) dans les
    shock_lookback_s avant qu'iRacing compte les points (`since_s` : la première des deux hausses, quand il
    les a comptés en deux fois). Sans accéléromètre : l'instant du compteur."""
    t = channels["t"]
    lat, lon = channels.get("lat_accel_g"), channels.get("long_accel_g")
    if not lat or not lon:
        return counted_s
    first = max(1, bisect.bisect_left(t, (counted_s if since_s is None else since_s) - s.shock_lookback_s))
    jolts = [(abs(lat[i] - lat[i - 1]) + abs(lon[i] - lon[i - 1]), t[i])
             for i in range(first, bisect.bisect_right(t, counted_s))
             if None not in (lat[i], lat[i - 1], lon[i], lon[i - 1])]
    return max(jolts, key=lambda j: j[0])[1] if jolts else counted_s


class Contact(NamedTuple):
    """Un contact fort avec une voiture, compté par iRacing."""
    at_s: float               # instant du choc
    points: int
    rises: tuple[float, ...]  # instants où le compteur monte pour lui


def contacts(channels: dict | None, s: Settings) -> list[Contact]:
    """Mes contacts forts selon le compteur d'iRacing. Une hausse d'au moins contact_points, ou deux pertes de contrôle
    (loss_points) de suite. Deux contacts à moins d'incident_merge_s l'un de l'autre sont le même accrochage. Une hausse
    pendant une coupure de l'enregistrement (deux .ibt) n'a pas d'instant : ignorée."""
    hits: list[tuple[tuple[float, ...], int]] = []   # hausses du choc, points
    loss_s: float | None = None                      # perte de contrôle qu'aucun choc n'a encore remplacée
    for r in counted_rises(channels):
        if r.at_s - r.since_s > s.shock_lookback_s:
            continue
        if r.points >= s.contact_points:
            hits.append(((r.at_s,), r.points))
            loss_s = None
        elif r.points == s.loss_points and loss_s is not None and r.at_s - loss_s <= s.incident_merge_s:
            hits.append(((loss_s, r.at_s), 2 * r.points))
            loss_s = None
        elif r.points == s.loss_points:
            loss_s = r.at_s
    out: list[Contact] = []
    for rises, points in hits:
        if out and rises[0] - out[-1].rises[-1] <= s.incident_merge_s:
            out[-1] = Contact(out[-1].at_s, out[-1].points + points, out[-1].rises + rises)
        else:
            out.append(Contact(shock_s(channels, rises[-1], s, since_s=rises[0]), points, rises))
    return out


def count_points(faults: list[Event], channels: dict | None, s: Settings, known: list[Event] | tuple = ()) -> None:
    """Les points d'incident qu'iRacing m'a comptés pour chacune de mes fautes (`Event.counted_points`, en place). Un point ne va
    qu'à une faute (`_owner`) : ceux d'un contact sont à celle qu'il a causée (`qualify_impacts`), ceux de `known`, mes fautes
    déjà comptées, leur restent. None si un trou de l'enregistrement a pu en cacher un."""
    taken = {at for c in contacts(channels, s) for at in c.rises} | {r.at_s for e in known for r in e.counted_points or []}
    own: dict[int, list] = {id(e): [] for e in faults}
    for r in counted_rises(channels):
        fault = _owner(r.at_s, faults) if r.dated and r.at_s not in taken else None
        if fault is not None:
            own[id(fault)].append(r)
    for e in faults:
        a, b = _window(e)
        hidden = may_miss_incidents(channels, a - SAME_INCIDENT_S, b + SAME_INCIDENT_S)
        e.counted_points = None if hidden else own[id(e)]


def _window(e: Event) -> tuple[float, float]:
    return e.incident_window or (e.peak_s, e.peak_s)


def _owner(at: float, faults: list[Event]) -> Event | None:
    """Ma faute pour laquelle iRacing a compté un point à cet instant, à SAME_INCIDENT_S au plus : celle qui commence au plus
    près, même pendant le retour au rythme de la précédente. iRacing compte au début d'une faute (dans mes courses, 6 fois sur
    7 de 0,1 s avant à 1,5 s après ; l'autre, 2,6 s avant) : un écart avant ce début pèse double. Un choc nu n'a que ses
    propres points."""
    near = [e for e in faults if not e.bare_shock
            and _window(e)[0] - SAME_INCIDENT_S <= at <= _window(e)[1] + SAME_INCIDENT_S]
    return min(near, key=lambda e: max(at - _window(e)[0], 2 * (_window(e)[0] - at)), default=None)


def touched_car(trace: Trace, race: Race, s: Settings, time_s: float) -> int | None:
    """La voiture touchée : la seule à moins d'une longueur de la mienne à l'instant du choc. None s'il y
    en a plusieurs (à trois de front, rien ne dit laquelle) ou aucune (positions décalées par le réseau)."""
    k = max(0, bisect.bisect_right(trace.t, time_s) - 1)
    around = range(k, min(k + 2, len(trace)))   # les deux relevés qui encadrent le choc
    near = [c for c in trace.cars if c != trace.player and any(
        trace.on_track(c, j) and (d := apart_m(trace, race, c, j)) is not None and abs(d) <= s.contact_length_m
        for j in around)]
    return near[0] if len(near) == 1 else None


def _explains(e: Event, shock: float, s: Settings) -> bool:
    """Le choc a causé cette faute : elle commence au plus incident_merge_s après lui. Une faute sans
    fenêtre (marqueur d'incident du replay seul) est le choc lui-même, à quelques secondes près."""
    if e.incident_window is None:
        return e.start_s <= shock <= e.end_s
    return e.incident_window[0] - s.incident_merge_s <= shock <= e.incident_window[1]


def _own_cause(fault: Event, events: list[Event]) -> None:
    """Un contact a sa propre cause : la faute n'est plus la suite de dégâts plus anciens
    (`faults.follows_damage`), ni une perte de contrôle seul."""
    if "after_damage" in fault.tags:
        lap = fault.details.pop("damage_lap", None)
        for e in events:
            if e.lap == lap and "damage" in e.tags and e is not fault:
                e.details.pop("failure_after_s", None)
    fault.tags = [x for x in fault.tags if x not in ("after_damage", "lost_control")]


def qualify_impacts(trace: Trace, race: Race, s: Settings, events: list[Event], channels: dict | None) -> list[Event]:
    """Note chaque contact compté par iRacing sur ma faute qu'il a causée (en place) ; un choc sans
    faute vue par le replay est un nouvel incident, renvoyé à part : son `id` ne doit pas décaler ceux
    des événements filmés. Un tel choc ne m'a pas ralenti : sa fenêtre se réduit à son instant, et une
    place perdue juste après reste un dépassement subi. À appliquer avant `causes.link_causes`."""
    new = []
    for shock, points, _ in contacts(channels, s):
        if not race.racing(trace.player, shock):
            continue
        opponent = touched_car(trace, race, s, shock)
        fault = next((e for e in events if e.type in MY_FAULTS and _explains(e, shock, s)), None)
        if fault is None:
            fault = Event("incident", shock, shock, shock, 65)
            new.append(fault)
        if fault.incident_window is None:   # choc que le replay n'a pas vu, ou marqueur posé jusqu'à 3 s après
            k = trace.index_at(shock)
            fault.start_s, fault.end_s, fault.peak_s = shock - 6, shock + 6, shock
            fault.lap, fault.incident_window = lap_of(trace, k), (shock, shock)
            fault.position_before = fault.position_after = race.standing.position(trace.player, k)
        else:
            fault.incident_window = (min(fault.incident_window[0], shock), fault.incident_window[1])
            _own_cause(fault, events)
            if fault.type != "incident":
                fault.iracing_type, fault.evidence["replay_kind"] = "incident", fault.type
        if opponent is not None and opponent != fault.opponent:   # à plusieurs, celui que le replay voyait reste
            fault.opponent, fault.my_reaction = opponent, None
        if "probable_contact" not in fault.tags:
            fault.tags.append("probable_contact")
        fault.evidence["incident_points"] = points
        fault.sources.append("telemetry")
    return new
