"""Moments forts de ma voiture à partir d'une trace de course : ce qu'on filme et comment.

Les événements de la course (dépassements, batailles, incidents…) viennent de la brique
`iretro.events`, seule à les détecter : ce module lit son document events.json et ne détecte rien
(étape 4 de la centralisation, conception du 20/12/2026). Il en fait des moments forts : il choisit
ceux qu'on filme, leur caméra et leurs ralentis, les regroupe en clips avec leur overlay, puis écrit
le fichier moments.json lu par la capture. Chaque moment renvoie à son événement (`event_id`).

Entrée : une trace (.jsonl ou .jsonl.gz, voir docs/format-trace.md) et ses événements (events.json,
docs/format-events.md) ; en ligne de commande, les événements sont calculés depuis la trace seule.
Sortie : un fichier JSON avec
  - « moments » : chaque événement détecté, horodaté en temps de session
    (SessionTime, celui que replay_search_session_time attend), avec un
    score de 0 à 100, une caméra suggérée et une phrase de description ;
  - « clips » : les moments regroupés en extraits, chacun avec son plan de caméras et ses
    ralentis éventuels ;
  - « race_camera_plan » : le plan de caméras de toute la course, filmée une seule fois (prise
    unique) ; les clips y sont découpés.

Usage : python -m iretro.highlights trace.jsonl.gz [-o moments.json] [--score-min 25]
"""
from __future__ import annotations

import argparse
import dataclasses
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .events import Event, Race, find_race, gap_s, lap_of, neighbour_gaps
from .events import Settings as DetectionSettings
from .events import document as events_document
from .formats import MOMENTS, write_json
from .trace import Trace, load

# ---------------------------------------------------------------- réglages


@dataclass
class Settings(DetectionSettings):
    """Réglages de la détection (iretro.events) et, en plus, ceux du montage : clips et caméras."""
    long_battle_s: float = 30.0      # au-delà, on ne garde que les passages les plus serrés
    clip_merge_gap_s: float = 2.0
    # Caméra selon l'écart réel avec mes voisins (décision du 20/12/2026, retour sur la vidéo d'Oulton Park 5)
    cam_back_s: float = 0.5          # voiture à moins de 0,5 s derrière : Chase reculée…
    cam_back_release_s: float = 0.7  # … gardée tant qu'elle reste à moins de 0,7 s (pas de va-et-vient)
    cam_side_s: float = 0.1          # voiture devant à moins de 0,1 s : côte à côte, Chase reculée
    cam_lead_s: float = 1.0          # on passe sur la caméra plus large 1 s avant, pour voir arriver
    cam_min_shot_s: float = 3.0      # plan le plus court : une coupe trop rapide rend mal


# Rôles de caméra -> groupes iRacing, par ordre de préférence.
# Décision du 19/12/2026 : uniquement des caméras qui suivent ma voiture. Jamais de TV.
# Décision du 20/12/2026 (Quentin) : deux caméras stables d'iRacing.
# - « chase » : la Chase, derrière ma voiture ;
# - « chase_back » (Chase reculée) : la Far Chase, où l'on voit aussi la voiture juste
#   derrière ou à côté. Abaissée dans l'outil caméra là où un réglage existe (Oulton Park),
#   d'origine ailleurs.
# Pas de caméra lointaine : essayée le 20/12 (Gyro 50 m derrière, en téléobjectif), elle
# tremble et ne montre la voiture qui suit qu'à moins de 0,6 s. Pas de vue vers l'arrière
# (Rear Chase) : le sujet passerait sur l'adversaire. Pas de caméra roue.
CAMERA_GROUPS = {
    "chase": ["Chase", "Far Chase"],
    "chase_back": ["Far Chase", "Chase"],
}
DEFAULT_ROLE = "chase"
AUTO_ROLE = "auto"   # caméra choisie instant par instant selon l'écart (GapCameras)
# Ordre de priorité quand deux caméras se disputent un instant : la plus large l'emporte
CAMERA_PRIORITY = {"chase": 0, "chase_back": 1}

# Caméra selon la situation (décision du 20/12/2026). Sur un incident, toujours la Chase.
# Partout ailleurs, la caméra suit l'écart réel avec la voiture de derrière ou de devant
# (GapCameras) : voiture à moins de 0,5 s derrière ou côte à côte = Chase reculée ;
# sinon Chase (attaque devant, personne derrière, voiture trop loin pour être vue).
CAMERA_BY_SITUATION = {
    "attack": AUTO_ROLE,
    "defense": AUTO_ROLE,
    "start": AUTO_ROLE,
    "finish": AUTO_ROLE,
    "pit_exit": AUTO_ROLE,
    "incident": "chase",
}
# Groupes interdits, même en dernier recours (comparaison sur le début du nom)
FORBIDDEN_GROUPS = ("tv", "blimp", "chopper", "scenic", "pit lane", "pit")

LABELS = {
    "depart": "Départ",
    "depassement_gagne": "Dépassement",
    "depassement_perdu": "Dépassement subi",
    "bataille": "Bataille",
    "incident": "Incident",
    "sortie_piste": "Sortie de piste",
    "erreur": "Erreur",
    "incident_evite": "Incident évité",
    "arrivee": "Arrivée serrée",
    "sortie_stand": "Sortie des stands",
}


@dataclass
class Moment:
    type: str
    start_s: float
    end_s: float
    peak_s: float
    score: int
    lap: int | None = None
    opponent: int | None = None
    camera_plan: list[tuple[float, float, str]] = field(default_factory=list)
    slow_motion: list[tuple[float, float]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    position_before: int | None = None
    position_after: int | None = None
    key_windows: list[tuple[float, float]] = field(default_factory=list)  # sous-fenêtres à garder (batailles longues)


def situation(e: Event) -> str:
    """La situation d'un événement, qui choisit sa caméra (CAMERA_BY_SITUATION)."""
    if e.type == "depart":
        return "start"
    if e.type == "depassement_gagne":
        return "attack"
    if e.type == "depassement_perdu":
        # dépassé pendant mon propre incident : on filme l'incident, pas une défense
        return "incident" if "pendant_mon_incident" in e.tags else "defense"
    if e.type == "bataille":
        return "defense" if e.details.get("role") == "defense" else "attack"
    if e.type == "arrivee":
        return "finish"
    if e.type == "sortie_stand":
        return "pit_exit"
    return "incident"   # erreur, sortie de piste, incident, incident évité


def slow_motion(e: Event) -> list[tuple[float, float]]:
    """Ralentis d'un événement : un contact, un choc avec dégâts, un incident compté par iRacing
    sans ralentissement repéré, une arrivée très serrée."""
    t0 = e.peak_s
    if "contact_probable" in e.tags:
        return [(t0 - 1.5, t0 + 2.5)]
    if "choc_avec_degats" in e.tags:
        return [(t0 - 2.0, t0 + 2.0)]
    if e.type == "incident" and ("points" in e.details or e.details.get("marqueur_replay")):
        return [(t0 - 1.5, t0 + 2.5)]
    if e.type == "arrivee" and e.details["ecart_s"] < 0.3:
        return [(t0 - 1.5, t0 + 1.0)]
    return []


# Noms de moments.json (format en français, inchangé) pour les noms anglais de la brique des
# événements : type, étiquettes, clés et valeurs des détails. Un nom absent est gardé tel quel ; un
# test vérifie qu'il n'y en a aucun.
MOMENT_TYPES = {
    "start": "depart", "overtake": "depassement_gagne", "overtaken": "depassement_perdu", "battle": "bataille",
    "mistake": "erreur", "off_track": "sortie_piste", "incident": "incident", "avoidance": "incident_evite",
    "close_finish": "arrivee", "pit_exit": "sortie_stand",
}
MOMENT_TAGS = {
    "opponent_in_trouble": "erreur_adverse", "during_my_incident": "pendant_mon_incident",
    "attack": "attaque", "defense": "defense", "probable_contact": "contact_probable", "damage": "choc_avec_degats",
    "lost_control": "perte_de_controle", "after_damage": "suite_choc", "replay_marker": "marqueur_replay",
    "last_lap": "dernier_tour", "my_stop": "mon_arret", "opponent_stop": "sortie_adversaire",
}
MOMENT_DETAILS = {
    "places_first_lap": "places_premier_tour", "duration_s": "duree_s", "min_gap_s": "ecart_min_s",
    "position_changes": "changements_de_position", "role": "role", "time_lost_s": "temps_perdu_s",
    "min_speed_pct": "vitesse_min_pct", "off_track": "hors_piste", "pace_after_pct": "rythme_apres_pct",
    "time_lost_after_s": "temps_perdu_ensuite_s", "damage_lap": "choc_lap", "failure_after_s": "suite_s",
    "incident_points": "points", "replay_marker": "marqueur_replay", "gap_s": "ecart_s",
    "opponent_time_lost_s": "temps_perdu_adversaire_s", "ahead": "devant", "gap_at_exit_s": "ecart_sortie_s",
    "close_s": "duree_proche_s", "exchange": "echange", "stop_s": "arret_s",
    "pit_entry_s": "entree_stand_s", "pit_exit_s": "sortie_stand_s", "places_from_stop": "places_arret",
}
MOMENT_VALUES = {"attack": "attaque", "defense": "defense", "gained": "gagne", "lost": "perdu"}
# Les types d'events.json que le montage filme. Ne le sont pas : l'incident d'une voiture proche sans
# réaction de ma part (`nearby_incident`, règle 1 : pas un incident pour moi), l'attaque et la défense
# probables d'un virage et le côte à côte, que la vidéo montre dans leur bataille.
FILMED_KINDS = frozenset(MOMENT_TYPES)


def battle_role(e: dict, by_id: dict[str, dict]) -> str | None:
    """Le rôle d'une bataille d'events.json : celui de ses moments (règle 4 : attaque ou défense
    probables dans un virage), quand ils disent tous la même chose ; None sinon (pas d'analyse des
    virages, côte à côte seulement, ou attaque et défense mêlées)."""
    roles = {by_id[c]["kind"] for c in e.get("children") or [] if c in by_id} & {"attack", "defense"}
    return roles.pop() if len(roles) == 1 else None


def event_of(e: dict, by_id: dict[str, dict]) -> Event:
    """L'événement d'une entrée d'events.json, tel que le montage le lit (noms anglais) : son type
    (`kind`, qualifié par ma réaction et le verdict d'iRacing), ses étiquettes et les détails que le
    montage connaît (les chiffres qui justifient le jugement, `evidence`, restent dans events.json).
    Une bataille reçoit le rôle de ses moments ; l'incident où j'ai touché la voiture d'un autre est
    filmé comme un contact (ralenti)."""
    tags = list(e.get("tags") or [])
    details = {k: v for k, v in (e.get("details") or {}).items() if k in MOMENT_DETAILS}
    if e["kind"] == "battle" and (role := battle_role(e, by_id)):
        tags.append(role)
        details["role"] = role
    if e["kind"] == "incident" and e.get("my_reaction") == "contact" and "probable_contact" not in tags:
        tags.append("probable_contact")
    return Event(e["kind"], e["start_s"], e["end_s"], e["peak_s"], int(e["score"]), lap=e.get("lap"),
                 opponent=(e.get("opponent") or {}).get("car_idx"), tags=tags, details=details,
                 position_before=e.get("position_before"), position_after=e.get("position_after"),
                 key_windows=[(a, b) for a, b in e.get("key_windows") or []])


def pit_stop_of(st: dict) -> dict:
    """Un arrêt aux stands d'events.json avec les valeurs de moments.json (échange en français)."""
    action = st.get("exit_action")
    if action and "exchange" in action:
        action = dict(action, exchange=MOMENT_VALUES.get(action["exchange"], action["exchange"]))
    return dict(st, exit_action=action) if "exit_action" in st else dict(st)


def legacy(e: Event) -> Event:
    """L'événement avec les noms de moments.json (en français) : le montage et ses textes les lisent."""
    value = lambda v: MOMENT_VALUES.get(v, v) if isinstance(v, str) else v  # noqa: E731
    return dataclasses.replace(e, type=MOMENT_TYPES.get(e.type, e.type), tags=[MOMENT_TAGS.get(t, t) for t in e.tags],
                               details={MOMENT_DETAILS.get(k, k): value(v) for k, v in e.details.items()})


def moment_of(e: Event) -> Moment:
    """Le moment fort d'un événement : l'événement, filmé sur toute sa durée avec la caméra de sa
    situation, et ses ralentis (noms de moments.json)."""
    e = legacy(e)
    return Moment(e.type, e.start_s, e.end_s, e.peak_s, e.score, lap=e.lap, opponent=e.opponent,
                  camera_plan=[(e.start_s, e.end_s, CAMERA_BY_SITUATION[situation(e)])], slow_motion=slow_motion(e),
                  tags=e.tags, details=e.details, position_before=e.position_before, position_after=e.position_after,
                  key_windows=e.key_windows)


# ---------------------------------------------------------------- clips

def clip_windows(m: Moment, s: Settings) -> list[tuple[float, float]]:
    if m.type == "bataille" and m.end_s - m.start_s > s.long_battle_s:
        if m.key_windows:
            return [(a - 5, b + 5) for a, b in m.key_windows]
        return [(m.peak_s - 10, m.peak_s + 10)]
    return [(m.start_s, m.end_s)]


def build_clips(moments: list[Moment], ids: dict[int, str], s: Settings) -> list[dict]:
    pieces = []
    for i, m in enumerate(moments):
        for a, b in clip_windows(m, s):
            pieces.append((a, b, i))
    pieces.sort()
    groups: list[dict] = []
    for a, b, i in pieces:
        if groups and a <= groups[-1]["end"] + s.clip_merge_gap_s:
            g = groups[-1]
            g["end"] = max(g["end"], b)
            g["members"].append((a, b, i))
        else:
            groups.append({"start": a, "end": b, "members": [(a, b, i)]})
    clips = []
    for n, g in enumerate(groups, 1):
        idx = sorted({i for _, _, i in g["members"]})
        segs = []
        for a, b, i in g["members"]:
            m = moments[i]
            for x, y, cam in m.camera_plan:
                x, y = max(x, a), min(y, b)
                if y > x:  # une bataille cède la caméra aux moments plus précis qu'elle contient
                    segs.append((x, y, cam, m.score - (30 if m.type == "bataille" else 0)))
        plan = _resolve_plan(segs, g["start"], g["end"])
        slow = sorted({sm for i in idx for sm in moments[i].slow_motion})
        best = max(moments[i].score for i in idx)
        clips.append({
            "id": f"c{n:02d}",
            "start_s": round(g["start"], 2), "end_s": round(g["end"], 2),
            "duration_s": round(g["end"] - g["start"], 1),
            "score": min(100, best + 5 * (len(idx) - 1)),
            "moments": [ids[i] for i in idx],
            "camera_plan": plan,
            "slow_motion": [{"from_s": round(a, 2), "to_s": round(b, 2)} for a, b in slow],
        })
    return clips


def _resolve_plan(segs, start, end):
    """Pour chaque instant, la caméra du moment le mieux noté qui en propose une.

    Le rôle AUTO_ROLE est remplacé ensuite par la caméra selon l'écart (camera_by_gap),
    puis les plans trop courts sont fondus (smooth_plan)."""
    if not segs:
        return [{"from_s": start, "to_s": end, "role": AUTO_ROLE}]
    cuts = sorted({start, end, *[x for x, *_ in segs], *[y for _, y, *_ in segs]})
    plan = []
    for x, y in zip(cuts, cuts[1:]):
        if y <= start or x >= end:
            continue
        cover = [sg for sg in segs if sg[0] <= x and sg[1] >= y]
        role = max(cover, key=lambda sg: sg[3])[2] if cover else (plan[-1]["role"] if plan else AUTO_ROLE)
        if plan and plan[-1]["role"] == role and abs(plan[-1]["to_s"] - x) < 1e-6:
            plan[-1]["to_s"] = y
        else:
            plan.append({"from_s": x, "to_s": y, "role": role})
    return plan


class GapCameras:
    """Caméra selon l'écart réel avec mes voisins, instant par instant (décision du 20/12/2026).

    - Une voiture à moins de cam_back_s derrière moi, ou côte à côte (moins de
      cam_side_s devant) : Chase reculée, pour voir les deux voitures.
    - Sinon (attaque devant, personne derrière) : Chase.
    On passe sur la Chase reculée cam_lead_s en avance, pour voir la voiture arriver."""

    def __init__(self, trace: Trace, race: Race, s: Settings):
        self.trace, self.race, self.s = trace, race, s
        self.near = neighbour_gaps(trace, race, race.start_s)

    def neighbours(self, k: int) -> tuple[tuple[int, float] | None, tuple[int, float] | None]:
        ahead = behind = None
        for c, gaps in self.near.items():
            g = gaps[k]
            if g is None:
                continue
            if g >= 0:
                ahead = (c, g)
            else:
                behind = (c, g)
        return ahead, behind

    def raw_role(self, k: int, previous: str | None) -> str:
        s = self.s
        k = max(k, self.trace.index_at(self.race.start_s + 0.5))   # sur la grille : comme au départ
        ahead, behind = self.neighbours(k)
        back_limit = s.cam_back_release_s if previous == "chase_back" else s.cam_back_s
        if behind is not None and -behind[1] <= back_limit:
            return "chase_back"
        if ahead is not None and ahead[1] <= s.cam_side_s:
            return "chase_back"
        return "chase"

    def segments(self, start: float, end: float) -> list[dict]:
        tr, s = self.trace, self.s
        ks = list(range(tr.index_at(start), tr.index_at(end + s.cam_lead_s) + 1))
        raw: list[str] = []
        for k in ks:
            raw.append(self.raw_role(k, raw[-1] if raw else None))
        plan: list[dict] = []
        last = 0   # dernier échantillon dans la seconde qui vient (temps croissants : fenêtre glissante,
        #            pour que le plan de toute la course se calcule en un passage)
        for i, k in enumerate(ks):
            x = tr.t[k]
            if x > end:
                break
            last = max(last, i)
            while last + 1 < len(ks) and tr.t[ks[last + 1]] <= x + s.cam_lead_s:
                last += 1
            # la caméra la plus large prévue dans la seconde qui vient
            role = max(raw[i:last + 1], key=CAMERA_PRIORITY.__getitem__)
            a = max(start, x)
            if plan and plan[-1]["role"] == role:
                continue
            if plan:
                plan[-1]["to_s"] = a
            plan.append({"from_s": a, "to_s": end, "role": role})
        if not plan:
            return [{"from_s": start, "to_s": end, "role": DEFAULT_ROLE}]
        plan[0]["from_s"] = start
        return [p for p in plan if p["to_s"] > p["from_s"]]


def smooth_plan(plan: list[dict], min_s: float) -> list[dict]:
    """Pas de plan plus court que min_s : une Chase reculée trop brève est
    allongée (elle montre l'action), les autres plans trop courts sont fondus
    dans le précédent."""
    def merge_same(pl):
        out = []
        for p in pl:
            if out and out[-1]["role"] == p["role"]:
                out[-1]["to_s"] = p["to_s"]
            else:
                out.append(dict(p))
        return out

    plan = merge_same(plan)
    if not plan:
        return plan
    end = plan[-1]["to_s"]
    i = 0
    while i < len(plan):
        p = plan[i]
        if CAMERA_PRIORITY.get(p["role"], 0) > 0 and p["to_s"] - p["from_s"] < min_s:
            p["to_s"] = min(end, p["from_s"] + min_s)
            j = i + 1
            while j < len(plan) and plan[j]["to_s"] <= p["to_s"]:
                plan.pop(j)
            if j < len(plan):
                plan[j]["from_s"] = p["to_s"]
        i += 1
    out: list[dict] = []
    for p in plan:
        if out and p["to_s"] - p["from_s"] < min_s:
            out[-1]["to_s"] = p["to_s"]
        else:
            out.append(dict(p))
    if len(out) > 1 and out[0]["to_s"] - out[0]["from_s"] < min_s:
        out[1]["from_s"] = out[0]["from_s"]
        out.pop(0)
    out = merge_same(out)
    for p in out:
        p["from_s"], p["to_s"] = round(p["from_s"], 2), round(p["to_s"], 2)
    return out


def apply_gap_cameras(clips: list[dict], cams: GapCameras, s: Settings) -> None:
    """Remplace le rôle AUTO_ROLE du plan de chaque clip par la caméra selon l'écart."""
    for c in clips:
        plan = []
        for p in c["camera_plan"]:
            if p["role"] == AUTO_ROLE:
                plan += cams.segments(p["from_s"], p["to_s"])
            else:
                plan.append(p)
        c["camera_plan"] = smooth_plan(plan, s.cam_min_shot_s)


def race_camera_plan(clips: list[dict], cams: GapCameras, start: float, end: float, s: Settings) -> list[dict]:
    """Plan de caméras de toute la course, pour la prise unique (décision du 20/12/2026) : la course
    entière est filmée une fois, et les moments y sont découpés. Hors des clips, la caméra selon
    l'écart (GapCameras) ; dans chaque clip, exactement son plan (Chase sur incident, Chase reculée
    quand une voiture est collée), pour qu'un moment découpé soit filmé comme son clip l'aurait été.
    Un plan hors clip plus court que cam_min_shot_s est fondu dans son voisin."""
    windows = sorted((c["start_s"], c["end_s"], c["camera_plan"]) for c in clips if c.get("camera_plan"))
    if end <= start:
        return []
    base = smooth_plan(cams.segments(start, end), s.cam_min_shot_s)
    pieces: list[dict] = []          # {"from_s", "to_s", "role", "clip": bool}
    cursor = start
    for a, b, plan in windows:
        a, b = max(a, cursor), min(b, end)
        if b <= a:
            continue
        pieces += [{**p, "from_s": max(p["from_s"], cursor), "to_s": min(p["to_s"], a), "clip": False}
                   for p in base if p["to_s"] > cursor and p["from_s"] < a]
        pieces += [{**p, "from_s": max(p["from_s"], a), "to_s": min(p["to_s"], b), "clip": True}
                   for p in plan if p["to_s"] > a and p["from_s"] < b]
        cursor = b
    pieces += [{**p, "from_s": max(p["from_s"], cursor), "clip": False} for p in base if p["to_s"] > cursor]
    pieces = [p for p in pieces if p["to_s"] - p["from_s"] > 1e-6]
    out: list[dict] = []
    for p in pieces:
        if out and out[-1]["role"] == p["role"]:
            out[-1]["to_s"] = p["to_s"]
            out[-1]["clip"] = out[-1]["clip"] or p["clip"]
        elif out and not p["clip"] and p["to_s"] - p["from_s"] < s.cam_min_shot_s:
            out[-1]["to_s"] = p["to_s"]           # bout de plan hors clip trop court : le plan d'avant continue
        elif out and not out[-1]["clip"] and out[-1]["to_s"] - out[-1]["from_s"] < s.cam_min_shot_s:
            out[-1].update(role=p["role"], to_s=p["to_s"], clip=p["clip"])   # idem, fondu dans le suivant
        else:
            out.append(dict(p))
    merged: list[dict] = []
    for p in out:
        if merged and merged[-1]["role"] == p["role"]:
            merged[-1]["to_s"] = p["to_s"]
        else:
            merged.append({"from_s": round(p["from_s"], 2), "to_s": round(p["to_s"], 2), "role": p["role"]})
    if merged:
        merged[0]["from_s"], merged[-1]["to_s"] = round(start, 2), round(end, 2)
    return merged


def role_at(clips: list[dict], time_s: float) -> str | None:
    for c in clips:
        for p in c["camera_plan"]:
            if p["from_s"] <= time_s <= p["to_s"]:
                return p["role"]
    return None


def overlay(trace: Trace, race: Race, start: float, end: float, step_s: float = 1.0) -> list[dict]:
    """Position, tour et écarts (au chrono) avec les voitures devant et derrière,
    environ une fois par seconde et à chaque changement de position."""
    me, t = trace.player, trace.t
    out: list[dict] = []
    last_t = None
    for k in range(trace.index_at(start), trace.index_at(end) + 1):
        if not (start - 0.5 <= t[k] <= end + 0.5):
            continue
        dp = trace.dist[me][k]
        if dp is None:
            continue
        pos = trace.position(me, k)
        lap = lap_of(trace, k)
        if race.laps and lap and lap > race.laps:
            lap = race.laps  # après le damier : on reste sur le dernier tour
        if last_t is not None and t[k] - last_t < step_s and out and out[-1]["position"] == pos:
            continue
        ahead = behind = None
        for c in trace.cars:
            dc = trace.dist[c][k]
            if c == me or dc is None:
                continue
            if dc > dp and (ahead is None or dc < trace.dist[ahead][k]):
                ahead = c
            if dc < dp and (behind is None or dc > trace.dist[behind][k]):
                behind = c
        ga = gap_s(trace, race, ahead, k) if ahead is not None else None
        gb = gap_s(trace, race, behind, k) if behind is not None else None
        out.append({
            "t": round(t[k], 2), "position": pos, "lap": lap,
            "gap_ahead_s": round(ga, 2) if ga is not None else None,
            "ahead": trace.name(ahead) if ahead is not None else None,
            "gap_behind_s": round(-gb, 2) if gb is not None else None,
            "behind": trace.name(behind) if behind is not None else None,
        })
        last_t = t[k]
    return out


def is_forbidden(group: str) -> bool:
    return (group or "").strip().lower().startswith(FORBIDDEN_GROUPS)


def camera_group(role: str, available: list[dict]) -> str:
    """Groupe iRacing pour un rôle. Ne renvoie jamais une caméra TV ou lointaine :
    si aucun candidat n'existe, on prend Chase puis toute caméra autorisée."""
    names = {(g.get("name") or "").lower(): g.get("name") for g in available}
    wanted = [c for c in CAMERA_GROUPS.get(role, []) + CAMERA_GROUPS[DEFAULT_ROLE] if not is_forbidden(c)]
    for cand in wanted:
        if not names or cand.lower() in names:
            return names.get(cand.lower(), cand)
    allowed = [n for n in names.values() if not is_forbidden(n)]
    return allowed[0] if allowed else wanted[0]


def describe(trace: Trace, m: Moment) -> str:
    opp = f"{trace.name(m.opponent)} (n°{trace.number(m.opponent)})" if m.opponent is not None and trace.number(m.opponent) \
        else (trace.name(m.opponent) if m.opponent is not None else "")
    tour = f"tour {m.lap}" if m.lap else ""
    d = m.details
    if m.type == "depart":
        g = d.get("places_premier_tour")
        txt = f"Départ depuis la P{m.position_before}"
        if g is not None:
            txt += f", P{m.position_after} à la fin du premier tour" + (f" ({g:+d})" if g else "")
        return txt + "."
    if m.type == "depassement_gagne":
        txt = f"Je dépasse {opp}, {tour} : P{m.position_before} → P{m.position_after}."
        return txt + (" Il venait de faire une erreur." if "erreur_adverse" in m.tags else "")
    if m.type == "depassement_perdu":
        txt = f"{opp} me dépasse, {tour} : P{m.position_before} → P{m.position_after}."
        return txt + (" Pendant mon incident." if "pendant_mon_incident" in m.tags else "")
    if m.type == "bataille":
        what = {"defense": "Défense face à", "attaque": "Attaque sur"}.get(d.get("role"), "Bataille avec")
        return (f"{what} {opp}, {tour}, pendant {d['duree_s']:.0f} s "
                f"(écart minimum {d['ecart_min_s']:.2f} s, {d['changements_de_position']} changement(s) de position).")
    if m.type in ("incident", "sortie_piste", "erreur"):
        base = {"incident": "Incident", "sortie_piste": "Sortie de piste", "erreur": "Erreur de pilotage"}[m.type]
        txt = f"{base}, {tour}"
        if "temps_perdu_s" in d:
            txt += f" : environ {d['temps_perdu_s']:.1f} s perdues"
        if d.get("points"):
            txt += f" : +{d['points']}x"
        if "perte_de_controle" in m.tags:
            txt = f"Perte de contrôle, {tour}" + txt[len(f"{base}, {tour}"):]
        if "contact_probable" in m.tags and opp:
            txt += f", contact probable avec {opp}"
        if "choc_avec_degats" in m.tags:
            txt = f"Choc avec dégâts, {tour} : la voiture roule ensuite à {d['rythme_apres_pct']} % de son rythme"
            if d.get("suite_s"):
                txt += f", puis lâche {d['suite_s']:.0f} s plus tard"
        if "suite_choc" in m.tags:
            txt += f", conséquence du choc du tour {d['choc_lap']}" if d.get("choc_lap") else ", conséquence du choc précédent"
        return txt + "."
    if m.type == "incident_evite":
        return f"{opp} part en incident {d['ecart_s']:.1f} s devant moi, {tour} : je l'évite."
    if m.type == "sortie_stand":
        if "mon_arret" in m.tags:
            txt = f"Sortie des stands, {tour}"
            if d.get("places_arret") is not None and m.position_before:
                txt += f" (P{m.position_before} avant l'arrêt)"
            sens = "derrière" if "attaque" in m.tags else "devant"
            txt += f" : je ressors {d['ecart_sortie_s']:.1f} s {sens} {opp}"
        else:
            sens = "devant" if "attaque" in m.tags else "derrière"
            txt = f"{opp} ressort des stands {d['ecart_sortie_s']:.1f} s {sens} moi, {tour}"
        if d["echange"] == "gagne":
            txt += " et je passe devant"
        elif d["echange"] == "perdu":
            txt += " et il passe devant"
        else:
            txt += ", bataille sans échange"
        if m.position_after:
            txt += f", P{m.position_after}"
        return txt + "."
    if m.type == "arrivee":
        sens = "devant" if d["devant"] else "derrière"
        return f"Arrivée serrée : je finis {d['ecart_s']:.3f} s {sens} {opp}, P{m.position_after}."
    return LABELS.get(m.type, m.type)


def detect(trace: Trace, settings: Settings | None = None, events: dict | None = None) -> dict:
    """Le document moments.json d'une course, à partir de ses événements : `events`, le document
    events.json calculé pour cette trace (`iretro.events.build`) ; sans lui, il est calculé ici depuis
    la trace seule. Aucune détection ici : le montage choisit, filme et découpe."""
    s = settings or Settings()
    doc = events if events is not None else events_document(trace, s)
    race = find_race(trace)
    by_id = {e["id"]: e for e in doc["events"]}
    filmed = [e for e in doc["events"] if e["kind"] in FILMED_KINDS]
    moments = [moment_of(event_of(e, by_id)) for e in filmed]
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
    out_moments = []
    for i, m in enumerate(moments):
        # caméra au point fort du moment, telle que filmée dans son clip
        cam = role_at(clips, m.peak_s) or DEFAULT_ROLE
        out_moments.append({
            "id": ids[i], "event_id": filmed[i]["id"], "type": m.type, "label": LABELS.get(m.type, m.type),
            "start_s": round(m.start_s, 2), "end_s": round(m.end_s, 2), "peak_s": round(m.peak_s, 2),
            "lap": m.lap, "score": int(m.score),
            "camera": {"role": cam, "group": camera_group(cam, trace.cameras), "car_idx": me, "car_number": trace.number(me)},
            "opponent": None if m.opponent is None else
            {"car_idx": m.opponent, "name": trace.name(m.opponent), "car_number": trace.number(m.opponent)},
            "position_before": m.position_before, "position_after": m.position_after,
            "slow_motion": [{"from_s": round(a, 2), "to_s": round(b, 2)} for a, b in m.slow_motion],
            "tags": m.tags, "details": m.details, "description": describe(trace, m),
        })
    k_end = trace.index_at(race.player_end(trace) + 0.5)
    while k_end > 0 and trace.dist[me][k_end] is None:  # replay coupé avant la ligne
        k_end -= 1
    return {
        "format": MOMENTS.name, "version": MOMENTS.version,   # docs/format-moments.md
        "iracing": trace.iracing,   # version du simulateur qui a produit la trace
        "player": {"car_idx": me, "name": trace.name(me), "car_number": trace.number(me)},
        "race": {
            "session_num": trace.session_num,
            "start_s": round(race.start_s, 2),
            "checkered_s": round(race.checkered_s, 2) if race.checkered_s else None,
            "finish_s": round(race.finish_s[me], 2) if me in race.finish_s else None,
            "laps": race.laps, "ref_lap_s": round(race.ref_lap_s, 3),
            "grid_position": trace.position(me, trace.index_at(race.start_s)),
            # résultat officiel d'iRacing s'il est dans le replay : juste même si le
            # replay s'arrête avant que tout le monde ait passé la ligne
            "finish_position": (trace.results.get(me) or {}).get("Position") or trace.position(me, k_end),
        },
        "moments": out_moments,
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


def summary(result: dict) -> str:
    r = result["race"]
    lines = [f"Course : départ P{r['grid_position']}, arrivée P{r['finish_position']}, "
             f"{r['laps']} tours, tour de référence {r['ref_lap_s']:.1f} s.",
             f"{len(result['moments'])} moments, {len(result['clips'])} clips "
             f"({sum(c['duration_s'] for c in result['clips']):.0f} s au total)."]
    for m in result["moments"]:
        mm, ss = divmod(int(m["peak_s"]), 60)
        lines.append(f"  {mm:3d}:{ss:02d}  [{m['score']:3d}] {m['label']:<20} {m['description']}")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("trace", help="fichier de trace .jsonl ou .jsonl.gz")
    p.add_argument("-o", "--output", help="fichier JSON de sortie (défaut : <trace>.moments.json)")
    p.add_argument("--score-min", type=int, default=25, help="score minimum d'un moment (défaut 25)")
    a = p.parse_args(argv)
    result = filter_score(detect(load(a.trace)), a.score_min)
    out = Path(a.output) if a.output else Path(str(a.trace).replace(".gz", "").replace(".jsonl", "") + ".moments.json")
    write_json(out, MOMENTS.stamp(result))   # le fichier demandé, quel que soit son nom
    print(summary(result))
    print(f"\nÉcrit : {out}")


if __name__ == "__main__":
    sys.exit(main())
