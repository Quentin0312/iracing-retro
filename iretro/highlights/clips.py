"""Les clips : les moments proches regroupés en extraits, avec la caméra du mieux noté à chaque instant."""
from __future__ import annotations

from .moment import AUTO_ROLE, CAMERA_BY_SITUATION, CONTACTS, Moment
from .settings import Settings


def clip_windows(m: Moment, s: Settings) -> list[tuple[float, float]]:
    """Ce qu'on filme d'un moment : tout, sauf d'une longue bataille, dont on garde les passages serrés.
    Une bataille réunie se filme morceau par morceau : réunir ne retire rien de la vidéo."""
    if m.type != "bataille":
        return [(m.start_s, m.end_s)]
    out = []
    for start, end, peak in m.pieces or [(m.start_s, m.end_s, m.peak_s)]:
        if end - start <= s.long_battle_s:
            out.append((start, end))
        else:
            close = [(a - 5, b + 5) for a, b in m.key_windows if start <= a and b <= end]
            out += close or [(peak - 10, peak + 10)]
    return out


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
            # un contact passe avant tout, même une faute mieux notée qui le suit de près, jusqu'au choc passé
            hold = min(b, m.peak_s + s.contact_hold_s)
            if m.situation in CONTACTS and m.type == "incident" and hold > a:
                segs.append((a, hold, CAMERA_BY_SITUATION[m.situation], 1000))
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
