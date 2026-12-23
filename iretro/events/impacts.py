"""Mes contacts comptés par iRacing dans la télémétrie : le compteur de points d'incident de ma voiture.

Le replay ne montre aucun choc : `faults.contact_car` déduit un contact d'une vraie perte de vitesse, et
un choc latéral qui ne ralentit pas la voiture lui échappe. Le compteur d'iRacing, gardé dans
telemetrie.json.gz (voie `incident_count`), donne ce choc à une demi-seconde près. Une sortie de piste
vaut 1 point, une perte de contrôle 2, un contact fort avec une voiture 4, et seul le plus grave d'un
enchaînement compte (docs/connaissances/regles-des-simulateurs.md) : une hausse de 3 (de 1 à 4) ou de 4
ne peut être qu'un contact. Une hausse de 2 est le plus souvent une perte de contrôle : elle ne dit rien.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
from itertools import pairwise

from ..trace import Trace
from .event import Event
from .neighbours import apart_m
from .race import Race, lap_of
from .settings import Settings
from .verdict import MY_FAULTS


def shock_s(channels: dict, counted_s: float, s: Settings) -> float:
    """Instant du choc : la plus forte secousse (accélération latérale et en long) dans les
    shock_lookback_s avant qu'iRacing compte les points. Sans accéléromètre : l'instant du compteur."""
    t = channels["t"]
    lat, lon = channels.get("lat_accel_g"), channels.get("long_accel_g")
    if not lat or not lon:
        return counted_s
    first = max(1, bisect.bisect_left(t, counted_s - s.shock_lookback_s))
    jolts = [(abs(lat[i] - lat[i - 1]) + abs(lon[i] - lon[i - 1]), t[i])
             for i in range(first, bisect.bisect_right(t, counted_s))
             if None not in (lat[i], lat[i - 1], lon[i], lon[i - 1])]
    return max(jolts, key=lambda j: j[0])[1] if jolts else counted_s


def contacts(channels: dict | None, s: Settings) -> list[tuple[float, int]]:
    """Mes contacts forts selon le compteur d'iRacing : (instant du choc, points comptés)."""
    t, count = (channels or {}).get("t"), (channels or {}).get("incident_count")
    if not t or not count:
        return []
    known = [(tk, n) for tk, n in zip(t, count) if n is not None]
    return [(shock_s(channels, tb, s), b - a) for (_, a), (tb, b) in pairwise(known) if b - a >= s.contact_points]


def touched_car(trace: Trace, race: Race, s: Settings, time_s: float) -> int | None:
    """La voiture touchée : la seule à moins d'une longueur de la mienne à l'instant du choc. None s'il y
    en a plusieurs (à trois de front, rien ne dit laquelle) ou aucune (positions décalées par le réseau)."""
    k = trace.index_at(time_s)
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


def qualify_impacts(trace: Trace, race: Race, s: Settings, events: list[Event], channels: dict | None) -> list[Event]:
    """Note chaque contact compté par iRacing sur ma faute qu'il a causée (en place) ; un choc sans
    faute vue par le replay est un nouvel incident, renvoyé à part : son `id` ne doit pas décaler ceux
    des événements filmés. Un tel choc ne m'a pas ralenti : sa fenêtre se réduit à son instant, et une
    place perdue juste après reste un dépassement subi. À appliquer avant `causes.link_causes`."""
    new = []
    for shock, points in contacts(channels, s):
        if not race.racing(trace.player, shock):
            continue
        opponent = touched_car(trace, race, s, shock)
        fault = next((e for e in events if e.type in MY_FAULTS and _explains(e, shock, s)), None)
        if fault is None:
            k = trace.index_at(shock)
            fault = Event("incident", shock - 6, shock + 6, shock, 65, lap=lap_of(trace, k),
                          incident_window=(shock, shock),
                          position_before=race.standing.position(trace.player, trace.index_at(shock - 2)),
                          position_after=race.standing.position(trace.player, trace.index_at(shock + 4)))
            new.append(fault)
        elif fault.incident_window is None:   # marqueur du replay, posé jusqu'à 3 s après : le choc donne l'instant
            fault.start_s, fault.end_s, fault.peak_s = shock - 6, shock + 6, shock
            fault.incident_window = (shock, shock)
        else:
            fault.incident_window = (min(fault.incident_window[0], shock), fault.incident_window[1])
            if fault.type != "incident":
                fault.iracing_type, fault.evidence["replay_kind"] = "incident", fault.type
        if opponent is not None:   # plusieurs voitures à côté : l'adversaire vu par le replay, s'il existe, reste
            fault.opponent = opponent
        if "probable_contact" not in fault.tags:
            fault.tags.append("probable_contact")
        fault.evidence["incident_points"] = points
        fault.sources.append("telemetry")
    return new
