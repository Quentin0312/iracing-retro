"""Caméra selon l'écart réel avec mes voisins, et plan de caméras des clips et de toute la course."""
from __future__ import annotations

from ..cameras import CAMERA_PRIORITY, DEFAULT_ROLE
from ..events import Race, neighbour_gaps
from ..trace import Trace
from .moment import AUTO_ROLE
from .settings import Settings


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
    l'écart (GapCameras) ; dans chaque clip, exactement son plan (Chase quand je perds le contrôle
    seul, Chase reculée sur un contact ou quand une voiture est collée, vue d'hélicoptère sur un choc
    en chaîne), pour qu'un moment découpé soit
    filmé comme son clip l'aurait été.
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
