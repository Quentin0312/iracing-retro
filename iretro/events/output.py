"""Le fichier `events.json` d'une course (format iretro.events, docs/format-events.md).

Clés et valeurs en anglais (règle des nouveaux formats) : celles des détecteurs, écrites telles
quelles. Le montage, lui, les traduit dans les noms de moments.json (`highlights.legacy`).
"""
from __future__ import annotations

import dataclasses
from pathlib import Path

from ..formats import ANALYSE, EVENTS, IRACING_LAPS, TELEMETRY, TRACE
from ..trace import Trace, load
from . import reaction
from .detection import EXCHANGE, Detection, Event, Settings, detect_events

def _car(trace: Trace, c: int | None) -> dict | None:
    return None if c is None else {"car_idx": c, "name": trace.name(c), "car_number": trace.number(c)}


def _r(x, nd=2):
    return None if x is None else round(x, nd)


def kind_of(e: Event) -> str:
    """Le type d'events.json. L'incident d'une voiture proche sans réaction de ma part n'est pas un
    incident évité (règle 1) : `nearby_incident`, que les pages n'affichent pas seul ; avec un
    contact, c'est mon incident. Une faute prend le type que lui donne le verdict d'iRacing (règle 3)."""
    if e.type == "avoidance" and e.my_reaction == reaction.NONE:
        return "nearby_incident"
    if e.type == "avoidance" and e.my_reaction == reaction.CONTACT:
        return "incident"
    return e.iracing_type or e.type


def event_entry(trace: Trace, e: Event, event_id: str, ids: dict[int, str] | None = None) -> dict:
    """L'entrée d'events.json d'un événement ; `ids` : l'id de chaque événement (par `id()`), pour `caused_by`."""
    ids = ids or {}
    cause = None if e.caused_by is None else ids.get(id(e.caused_by))
    tags, details = e.tags, e.details
    if e.type == "battle":   # règle 4 : pas de rôle global, ce sont ses moments qui le disent
        tags = [t for t in tags if t not in ("attack", "defense")]
        details = {k: v for k, v in details.items() if k != "role"}
    return {
        "id": event_id, "kind": kind_of(e),
        "start_s": _r(e.start_s), "end_s": _r(e.end_s), "peak_s": _r(e.peak_s),
        "lap": e.lap, "score": int(e.score), "opponent": _car(trace, e.opponent),
        "position_before": e.position_before, "position_after": e.position_after,
        "tags": list(tags),
        "details": {**details, **e.evidence},
        "key_windows": [[_r(a), _r(b)] for a, b in e.key_windows],
        "my_reaction": e.my_reaction, "cost_s": _r(e.cost_s), "caused_by": cause, "sources": list(e.sources),
        "corner": e.corner, "confidence": e.confidence, "children": [ids[id(c)] for c in e.children if id(c) in ids],
        "counted": e.counted,
    }


def document(trace: Trace, settings: Settings | None = None, found: Detection | None = None,
             telemetry: dict | None = None, iracing_laps: dict | None = None, analyse: dict | None = None) -> dict:
    """Le document events.json d'une trace. `found` : une détection déjà faite sur cette trace ;
    `telemetry` : les voies de telemetrie.json.gz de la course, quand elle existe ; `iracing_laps` :
    le verdict d'iRacing tour par tour (iracing_laps.json), quand il a été récupéré ; `analyse` :
    l'analyse de performance (analyse.json), pour l'attaque et la défense virage par virage."""
    s = settings or Settings()
    found = found or detect_events(trace, s, telemetry, iracing_laps, analyse)
    race, me = found.race, trace.player
    # e01… : les événements du montage, au rang qu'ils ont dans le replay seul ; puis les autres
    ids = {id(e): f"e{e.number:02d}" for e in found.events}
    last = max((e.number for e in found.events), default=0)
    ids |= {id(e): f"e{last + i + 1:02d}" for i, e in enumerate(found.moments)}
    listed = sorted(found.events + found.moments, key=lambda e: (e.start_s, -e.score))
    stops = []
    for st in found.pit_stops:
        st = dict(st, name=trace.name(st["car_idx"]))
        if st.get("exit_action"):
            st["exit_action"] = {k: EXCHANGE.get(v, v) if k == "exchange" else v for k, v in st["exit_action"].items()}
        stops.append(st)
    return {
        "format": EVENTS.name, "version": EVENTS.version,   # docs/format-events.md
        "iracing": trace.iracing,
        # données qui ont servi : le replay toujours, la télémétrie de ma voiture et le verdict d'iRacing quand ils existent
        "sources": ["replay"] + (["telemetry"] if telemetry else []) + (["iracing"] if found.used_verdict else [])
        + (["analyse"] if analyse else []),
        "settings": dataclasses.asdict(Settings(**{f.name: getattr(s, f.name) for f in dataclasses.fields(Settings)})),
        "player": _car(trace, me),
        "race": {
            "start_s": _r(race.start_s), "checkered_s": _r(race.checkered_s),
            "finish_s": _r(race.finish_s.get(me)), "laps": race.laps, "ref_lap_s": _r(race.ref_lap_s, 3),
        },
        # même ordre que les moments de moments.json
        "events": [event_entry(trace, e, ids[id(e)], ids) for e in listed],
        "pit_stops": stops,
        # mes tours : pression, part du tour gênée, air libre (décision du 20/12)
        "laps": found.laps,
    }


def compute(folder: Path, trace: Trace | None = None, settings: Settings | None = None) -> dict:
    """Le document events.json d'une course, sans l'écrire : à partir de sa trace (`trace`, déjà lue,
    sinon celle du dossier) et, quand ils existent dans le dossier, de la télémétrie de ma voiture
    (telemetrie.json.gz), du verdict d'iRacing (iracing_laps.json) et de l'analyse (analyse.json)."""
    folder = Path(folder)
    telem = TELEMETRY.read(folder)
    return document(trace if trace is not None else load(TRACE.path(folder)), settings,
                    telemetry=(telem or {}).get("channels") or None,
                    iracing_laps=IRACING_LAPS.read(folder), analyse=ANALYSE.read(folder))


def for_moments(folder: Path, trace: Trace | None = None, settings: Settings | None = None) -> dict:
    """Les événements d'où le montage tire les moments filmés, sans écrire events.json : à partir des
    seules données du replay et du verdict d'iRacing (iracing_laps.json), qui existent dès la
    capture. La capture (`retro`) et l'extraction (`course_data`) en tirent ainsi les mêmes moments,
    que l'analyse ou la télémétrie de la course existent déjà ou non ; events.json, lui, les prend en
    compte (`build`, étape des événements du lot), avec les mêmes `id` pour les événements filmés."""
    folder = Path(folder)
    return document(trace if trace is not None else load(TRACE.path(folder)), settings,
                    iracing_laps=IRACING_LAPS.read(folder))


def build(folder: Path, say=print, trace: Trace | None = None, settings: Settings | None = None) -> dict:
    """Calcule et écrit events.json dans le dossier d'une course (`compute`), et le renvoie."""
    folder = Path(folder)
    doc = compute(folder, trace, settings)
    EVENTS.write(folder, doc)
    say(f"{EVENTS.filename} : {len(doc['events'])} événements")
    return doc


def is_up_to_date(folder: Path) -> bool:
    """events.json existe, est à la version courante du format et plus récent que tout ce dont il
    est tiré : la trace, le verdict d'iRacing, la télémétrie de ma voiture et l'analyse de
    performance. Sinon l'étape des événements du lot le recalcule (et elle seule : un échec ne
    fait refaire ni l'extraction, ni l'analyse, ni la télémétrie)."""
    folder = Path(folder)
    doc = EVENTS.read(folder)   # garde la version écrite dans le fichier
    if doc is None or _version_tuple(doc.get("version")) < _version_tuple(EVENTS.version):
        return False
    t = EVENTS.path(folder).stat().st_mtime
    return all(not p.exists() or p.stat().st_mtime <= t
               for p in (TRACE.path(folder), IRACING_LAPS.path(folder), TELEMETRY.path(folder), ANALYSE.path(folder)))


def _version_tuple(v) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)
