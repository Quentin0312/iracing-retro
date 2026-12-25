"""Les moments de la course et où les voir : moments de la détection actuelle rapprochés de ceux de la
vidéo, clips, vidéo de la course entière."""
from __future__ import annotations

from pathlib import Path

from .. import compat
from ..formats import MY_FAULTS, passage
from .paths import relative


def merge_moments(retained: dict | None, full: dict) -> tuple[list[dict], list[dict]]:
    """Les moments de la détection actuelle, ceux de la vidéo marqués « retenu ».

    La détection actuelle fait foi pour les moments : une règle corrigée depuis
    la capture (ex. bataille limitée à ma voisine directe) s'applique aussi aux
    courses déjà capturées. moments.json (écrit à la capture) dit seulement ce
    qui est dans la vidéo : un moment actuel qui y correspond est « retenu » et garde
    son identifiant et son clip. Correspondent d'abord les moments du même événement
    d'events.json (`event_id`, depuis moments.json 1.3 : les id des événements filmés
    ne dépendent que du replay, ils restent quand le verdict d'iRacing ou la télémétrie
    requalifient l'événement) ; à défaut, même type, même adversaire, périodes qui se
    chevauchent (erreur, sortie de piste et incident comptent pour un même type, quel
    que soit l'adversaire, car la détection a pu requalifier le contact ; un incident
    évité et un incident face au même adversaire aussi : ma réaction a pu devenir un
    contact). Un moment de moments.json que la détection ne
    trouve plus sort des données ; son clip et moments.json restent intacts."""
    def usable(ms):  # un moment sans type ni instant lisibles est ignoré
        return [m for m in compat.as_list(ms) if isinstance(m, dict) and m.get("type")
                and compat.to_float(m.get("start_s")) is not None]

    def span(m):
        a = compat.to_float(m["start_s"])
        b = compat.to_float(m.get("end_s"))
        return a, max(a, b) if b is not None else a

    def opponent(m):
        return compat.as_dict(m.get("opponent")).get("car_idx")

    def kind(m):  # erreur, sortie de piste et incident : le même événement, que la détection a pu requalifier
        return "faute" if m["type"] in MY_FAULTS else m["type"]

    def overlap(r, m):
        """Recouvrement (s) de deux moments comparables, None s'ils ne le sont pas."""
        (a1, b1), (a2, b2) = span(r), span(m)
        if r.get("event_id") is not None and r.get("event_id") == m.get("event_id") \
                and min(b1, b2) - max(a1, a2) > -1:   # même événement, au même moment (règles inchangées)
            return float("inf")
        same_scene = {r["type"], m["type"]} == {"incident_evite", "incident"} and opponent(r) == opponent(m)
        if not same_scene and (kind(r) != kind(m) or (kind(m) != "faute" and opponent(r) is not None
                                                      and opponent(m) is not None and opponent(r) != opponent(m))):
            return None
        if kind(m) == "faute" and abs(a1 - a2) > 5:  # même faute : début décalé au plus de la recherche de la perte de contrôle
            return None
        if abs(a1 - a2) <= 1:  # même instant, à l'arrondi près (moments brefs)
            return max(b1 - a1, b2 - a2, 0) + 1
        o = min(b1, b2) - max(a1, a2)
        return o if o > 0 else None

    kept = usable(compat.as_dict(retained).get("moments"))
    clips = [c for c in compat.as_list(compat.as_dict(retained).get("clips") or full.get("clips"))
             if isinstance(c, dict) and c.get("id")]
    in_clip = {mid: c["id"] for c in clips for mid in compat.as_list(c.get("moments"))}
    current = usable(full.get("moments"))
    # chaque moment retenu va au moment actuel qui le recouvre le plus (un pour un)
    pairs = sorted(((o, i, j) for i, r in enumerate(kept) for j, m in enumerate(current)
                    if (o := overlap(r, m)) is not None), key=lambda p: -p[0])
    match: dict[int, dict] = {}
    used = set()
    for _, i, j in pairs:
        if i not in used and j not in match:
            used.add(i)
            match[j] = kept[i]
    # deux batailles filmées que la détection réunit maintenant en une : le clip de l'autre morceau la cite aussi
    joined = {kept[i].get("id"): match[j].get("id") for _, i, j in reversed(pairs)
              if i not in used and current[j]["type"] == "bataille"}
    out = []
    for j, m in enumerate(current):
        r = match.get(j)
        if r is not None:
            out.append({**m, "id": r.get("id"), "retenu": True, "clip": in_clip.get(r.get("id"))})
        else:
            out.append({**m, "id": f"x{str(m.get('id') or 'm')[1:]}", "retenu": False, "clip": None})
    out.sort(key=lambda m: (compat.to_float(m["start_s"]), -(compat.to_float(m.get("score")) or 0)))
    # un clip ne cite que des moments présents (illisible ou plus détecté)
    ids = {m.get("id") for m in out}
    clips = [{**c, "moments": list(dict.fromkeys(i for i in (joined.get(i, i) for i in compat.as_list(c.get("moments")))
                                                 if i in ids))} for c in clips]
    return out, clips


def clip_entries(clips: list[dict], captures: dict, folder: Path, root: Path, full_race: dict | None = None) -> list[dict]:
    """Les clips et la vidéo où les voir, choisis comme le montage (`plan_montage.construire`) : le passage
    dans la course entière (prise unique, décision du 20/12) s'il y est en entier, sinon le clip filmé à
    part (courses d'avant la prise unique), sinon ce qu'il reste du passage. `video_debut_s` : temps de
    session de la première image du fichier."""
    out = []
    for c in clips:
        cap = compat.as_dict(captures.get(c["id"]))
        f = folder / "clips" / (cap.get("fichier") or f"{c['id']}.mp4")
        video, video_start = (relative(f, root), cap.get("debut_s")) if f.exists() else (None, None)
        start, end, duration = c.get("start_s"), c.get("end_s"), c.get("duration_s")
        if compat.to_float(start) is not None and compat.to_float(end) is not None:
            # même découpe que le montage : coupée là où iRacing a coupé la capture
            p = passage(full_race, float(start), float(end))
            whole = p is not None and (p["start_s"], p["end_s"]) == (start, end)
            if p is not None and (whole or video is None) and (root / p["fichier"]).exists():
                video, video_start = relative(p["fichier"], root), p["debut_s"]
                if (p["start_s"], p["end_s"]) != (start, end):
                    start, end, duration = p["start_s"], p["end_s"], round(p["end_s"] - p["start_s"], 1)
        out.append({
            "id": c["id"], "moments": c.get("moments", []),
            "debut_s": start, "fin_s": end, "duree_s": duration,
            "score": c.get("score"), "cameras": c.get("camera_plan", []), "ralentis": c.get("slow_motion", []),
            "fichier": video,
            # temps de session de la première image : synchronise vidéo et données
            "video_debut_s": video_start,
        })
    return out


def videos(folder: Path, root: Path, full_race: dict | None) -> dict:
    retro = root / "videos" / f"{folder.name}.mp4"
    out = {"retrospective": {"fichier": relative(retro, root)} if retro.exists() else None, "course_entiere": None}
    if full_race and full_race.get("fichier"):
        segs = full_race.get("segments") or [{k: full_race.get(k) for k in ("fichier", "debut_s", "fin_s")}]
        out["course_entiere"] = {
            "fichier": relative(full_race["fichier"], root), "video_debut_s": full_race.get("debut_s"),
            "video_fin_s": full_race.get("fin_s"), "camera": full_race.get("camera"),
            "segments": [{"fichier": relative(s.get("fichier"), root), "video_debut_s": s.get("debut_s"),
                          "video_fin_s": s.get("fin_s")} for s in segs],
        }
    return out
