"""Le document moments.json d'une course, assemblé à partir de ses événements."""
from __future__ import annotations

from ..cameras import DEFAULT_ROLE, camera_group
from ..events import Race, find_race
from ..events import document as events_document
from ..formats import MOMENTS
from ..trace import Trace
from .chain import film_chain_contacts
from .clips import build_clips
from .gap_cameras import GapCameras, apply_gap_cameras, race_camera_plan, role_at
from .moment import Moment, event_of, follow_contacts, moment_of
from .names import FILMED_KINDS, LABELS, pit_stop_of
from .overlays import overlay
from .settings import Settings
from .texts import describe


def moment_doc(trace: Trace, m: Moment, moment_id: str, event_id: str, clips: list[dict]) -> dict:
    """Un moment tel qu'écrit dans moments.json, avec la caméra de son point fort dans son clip."""
    cam = role_at(clips, m.peak_s) or DEFAULT_ROLE
    me = trace.player
    return {
        "id": moment_id, "event_id": event_id, "type": m.type, "label": LABELS.get(m.type, m.type),
        "start_s": round(m.start_s, 2), "end_s": round(m.end_s, 2), "peak_s": round(m.peak_s, 2),
        "lap": m.lap, "score": int(m.score),
        "camera": {"role": cam, "group": camera_group(cam, trace.cameras), "car_idx": me, "car_number": trace.number(me)},
        "opponent": None if m.opponent is None else
        {"car_idx": m.opponent, "name": trace.name(m.opponent), "car_number": trace.number(m.opponent)},
        "position_before": m.position_before, "position_after": m.position_after,
        "slow_motion": [{"from_s": round(a, 2), "to_s": round(b, 2)} for a, b in m.slow_motion],
        "tags": m.tags, "details": m.details, "description": describe(trace, m),
    }


def race_doc(trace: Trace, race: Race) -> dict:
    """Le départ, le damier et mes places."""
    me = trace.player
    k_end = trace.index_at(race.player_end(trace) + 0.5)
    while k_end > 0 and trace.dist[me][k_end] is None:  # replay coupé avant la ligne
        k_end -= 1
    return {
        "session_num": trace.session_num,
        "start_s": round(race.start_s, 2),
        "checkered_s": round(race.checkered_s, 2) if race.checkered_s else None,
        "finish_s": round(race.finish_s[me], 2) if me in race.finish_s else None,
        "laps": race.laps, "ref_lap_s": round(race.ref_lap_s, 3),
        "grid_position": race.grid_position(trace, me),
        # résultat officiel d'iRacing s'il est dans le replay : juste même si le
        # replay s'arrête avant que tout le monde ait passé la ligne
        "finish_position": (trace.results.get(me) or {}).get("Position") or race.standing.position(me, k_end),
    }


def detect(trace: Trace, settings: Settings | None = None, events: dict | None = None) -> dict:
    """Le document moments.json d'une course, à partir de ses événements : `events`, le document
    events.json calculé pour cette trace (`iretro.events.for_moments`) ; sans lui, il est calculé ici depuis
    la trace seule. Aucune détection ici : le montage choisit, filme et découpe."""
    s = settings or Settings()
    doc = events if events is not None else events_document(trace, s)
    race = find_race(trace)
    by_id = {e["id"]: e for e in doc["events"]}
    # un virage raté (`corner`) vient de l'analyse, qui n'existe pas encore quand on filme
    filmed = [e for e in doc["events"] if e["kind"] in FILMED_KINDS and e.get("corner") is None]
    moments = [moment_of(event_of(e, by_id)) for e in filmed]
    film_chain_contacts(moments, trace, race, s)
    follow_contacts(moments)
    ids = {i: f"m{i + 1:02d}" for i in range(len(moments))}
    clips = build_clips(moments, ids, s)
    cams = GapCameras(trace, race, s)
    apply_gap_cameras(clips, cams, s)
    # Prise unique : toute la course (de l'ouverture de la session de course à la fin de la trace)
    # filmée avec ce plan ; il reprend le plan de chaque clip.
    whole = race_camera_plan(clips, cams, trace.t[0], trace.t[-1], s) if trace.t else []
    for c in clips:
        for p in c["camera_plan"]:
            p["group"] = camera_group(p["role"], trace.cameras)
        c["overlay"] = overlay(trace, race, c["start_s"], c["end_s"])
    for p in whole:
        p["group"] = camera_group(p["role"], trace.cameras)

    me = trace.player
    return {
        "format": MOMENTS.name, "version": MOMENTS.version,   # docs/format-moments.md
        "iracing": trace.iracing,   # version du simulateur qui a produit la trace
        "player": {"car_idx": me, "name": trace.name(me), "car_number": trace.number(me)},
        "race": race_doc(trace, race),
        "moments": [moment_doc(trace, m, ids[i], filmed[i]["id"], clips) for i, m in enumerate(moments)],
        "clips": clips,
        # Plan de caméras de toute la course (moments.json 1.2), filmé par la prise unique
        "race_camera_plan": whole,
        # Tous les arrêts aux stands de la course (données brutes, avec ou sans action en sortie)
        "pit_stops": [pit_stop_of(st) for st in doc["pit_stops"]],
    }


def filter_score(result: dict, score_min: int) -> dict:
    """Retire les moments sous le seuil (le départ est toujours gardé) et
    les clips qui n'en contiennent plus."""
    keep = {m["id"] for m in result["moments"] if m["score"] >= score_min or m["type"] == "depart"}
    result = dict(result)
    result["moments"] = [m for m in result["moments"] if m["id"] in keep]
    result["clips"] = [c for c in result["clips"] if any(i in keep for i in c["moments"])]
    return result
