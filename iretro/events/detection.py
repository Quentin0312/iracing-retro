"""Tous les événements de ma course, à partir de la trace du replay : l'assemblage des détecteurs.

Chaque famille d'événements a son module (`milestones`, `passes`, `battles`, `faults`, `avoided`) ; ils
partagent le contexte de la course (`race`), la place des autres voitures (`neighbours`), les
ralentissements (`slowdowns`) et les seuils (`settings`). Ici, l'ordre dans lequel ils se complètent :
la scène, le verdict d'iRacing (`verdict`), les causes (`causes`), puis les moments d'une bataille.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..stands import pit_stops
from ..trace import Trace
from . import laps as lap_view
from . import verdict
from .avoided import detect_avoided
from .battles import detect_battles, detect_contested, detect_side_by_side, group_battles, join_battles
from .causes import link_causes, link_dodges
from .event import Event
from .faults import detect_missed_corners, detect_my_incidents
from .impacts import qualify_impacts
from .milestones import apply_last_lap, detect_finish, detect_pit_exits, detect_start
from .neighbours import gap_s, neighbour_gaps, racing_gaps
from .passes import detect_overtakes
from .race import Race, find_race
from .settings import Settings
from .slowdowns import anomalies, incident_window


@dataclass
class Detection:
    """Ce que la détection tire d'une trace : le contexte de la course, mes événements (triés par
    début, le plus important d'abord à égalité) et tous les arrêts aux stands de la course."""
    race: Race
    events: list[Event]
    pit_stops: list[dict]
    used_verdict: bool = False   # le verdict d'iRacing a qualifié mes fautes
    moments: list[Event] = field(default_factory=list)   # attaque, défense, côte à côte, virage raté : pas pour le montage
    laps: list[dict] = field(default_factory=list)      # mes tours : pression, part gênée, air libre (`laps.py`)


def _identity(e: Event) -> tuple:
    """Le même événement d'une lecture de la scène à l'autre (`detect_events`)."""
    return e.type, e.opponent, e.peak_s


def detect_events(trace: Trace, settings: Settings | None = None, telemetry: dict | None = None,
                  iracing_laps: dict | None = None, analyse: dict | None = None) -> Detection:
    """Tous les événements de ma course. `telemetry` : les voies de telemetrie.json.gz
    (`channels`) quand un .ibt de la course existe ; elles précisent ma réaction et donnent mes contacts. `iracing_laps` :
    le verdict d'iRacing tour par tour (iracing_laps.json), qui qualifie mes fautes. `analyse` :
    l'analyse de performance (analyse.json), dont les virages situent l'attaque et la défense.

    `events` : les événements que le montage connaît (`highlights` en fait ses moments forts) ;
    `moments` : les autres (attaque, défense, côte à côte, virage raté), que seul events.json écrit."""
    s = settings or Settings()
    race = find_race(trace)
    me = trace.player
    slowdowns = {c: anomalies(trace, race, c, s) for c in trace.cars}
    # ralentir pour un arrêt au stand n'est pas un incident, mais explique une place perdue ou gagnée
    incidents = {c: [x for x in xs if not x["pits"]] for c, xs in slowdowns.items()}
    stopping = {c: [incident_window(trace, c, x, s) for x in xs if x["pits"]] for c, xs in slowdowns.items()}
    near = neighbour_gaps(trace, race, race.start_s + 5)
    faults = detect_my_incidents(trace, race, s, incidents)
    stops = pit_stops(trace, lambda c, k: gap_s(trace, race, c, k), race.start_s, race.standing, s.stands)
    pit_exits = detect_pit_exits(trace, race, s, stops)
    others = (detect_start(trace, race, s) + detect_battles(trace, race, s, near) + detect_finish(trace, race, s)
              + pit_exits)

    def scene(faults: list[Event], incidents: dict[int, list[dict]]) -> list[Event]:
        passes = detect_overtakes(trace, race, s, incidents, stopping, telemetry)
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
    events = join_battles(trace, race, s, near, events)
    struck = qualify_impacts(trace, race, s, events, telemetry)   # chocs que le replay ne montre pas
    events += struck
    apply_last_lap(trace, race, s, events)
    used_verdict = verdict.qualify_contacts(trace, events, iracing_laps)
    link_causes(events)
    used_verdict = verdict.qualify_faults(trace, events, iracing_laps) or used_verdict
    link_dodges(events)
    events.sort(key=lambda e: (e.start_s, -e.score))
    gaps = racing_gaps(trace, race)
    missed = detect_missed_corners(trace, race, s, events, analyse, stops)
    # un tour où iRacing note une faute que le replay n'a pas vue : le virage raté en est l'instant probable
    faulty = {e.lap for e in events if e.type in verdict.MY_FAULTS}
    verdict.qualify_faults(trace, [e for e in missed if e.lap not in faulty], iracing_laps)
    moments = detect_contested(trace, race, s, events, analyse, gaps) + detect_side_by_side(trace, race, s, near) + missed
    moments.sort(key=lambda e: (e.start_s, -e.score))
    for i, e in enumerate(moments):   # après tous les numéros donnés, même celui d'une faute retirée
        e.number = added + i + 1
    for i, e in enumerate(struck):
        e.number = added + len(moments) + i + 1
    group_battles(events, moments)
    laps = lap_view.laps_context(trace, race, gaps, s)
    return Detection(race=race, events=events, pit_stops=stops, used_verdict=used_verdict, moments=moments,
                     laps=laps)
