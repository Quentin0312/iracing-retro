"""Les moments de la semaine : l'action de la semaine et le montage."""
from __future__ import annotations

from ..values import rounded
from .donnees import CourseSemaine
from .evenements import evenement_du_moment
from .videos import fenetre_video

TYPES_ACTION = ("depassement_gagne", "bataille", "arrivee", "incident_evite")
MONTAGE_MAX_MOMENTS = 10
MONTAGE_MAX_S = 180.0
MONTAGE_MAX_PAR_COURSE = 3
MONTAGE_MAX_PAR_TYPE = {"depart": 1}     # et 2 pour les autres types, pour varier
MOMENT_LONG_S = 25.0         # un moment plus long est recentré sur son instant fort…
AVANT_PIC_S, APRES_PIC_S = 15.0, 10.0   # … de 15 s avant à 10 s après


def _segment(mo: dict) -> tuple[float, float]:
    a, b = mo["start_s"], mo["end_s"]
    pic = mo.get("peak_s") if mo.get("peak_s") is not None else (a + b) / 2
    if b - a > MOMENT_LONG_S:
        a, b = max(a, pic - AVANT_PIC_S), min(b, pic + APRES_PIC_S)
    return a, b


def tous_les_moments(courses: list[CourseSemaine]) -> list[dict]:
    """Tous les moments détectés de la semaine (retenus dans une vidéo ou non). Le montage les
    choisit d'après course.json (ses noms en français, `type`) ; `kind` et `tags` sont ceux de
    l'événement d'events.json au même instant, pour que l'appli le dise comme ailleurs (sans
    événement : `kind` null, l'appli garde le `label` du moment)."""
    out = []
    for c in courses:
        evenements = [e for e in (c.evenements or {}).get("events") or [] if isinstance(e, dict)]
        for mo in c.manifeste.get("moments") or []:
            if mo.get("start_s") is None or mo.get("end_s") is None:
                continue
            vids, a, b = fenetre_video(c.manifeste, *_segment(mo), mo.get("peak_s"))
            e = evenement_du_moment(mo, evenements)
            out.append({
                "id": f"{c.id}/{mo['id']}", "course": c.id, "date": c.date, "moment": mo["id"],
                "type": mo.get("type"), "kind": e.get("kind"), "label": mo.get("label"), "score": mo.get("score") or 0,
                "tour": mo.get("lap"), "tags": e.get("tags") if e else mo.get("tags") or [], "description": mo.get("description"),
                "adversaire": (mo.get("opponent") or {}).get("name"),
                "debut_s": rounded(a), "fin_s": rounded(b), "duree_s": rounded(b - a), "full_duration_s": rounded(mo["end_s"] - mo["start_s"]),
                "pic_s": mo.get("peak_s"),
                "video": vids[0] if vids else None})
    return out


def action_de_la_semaine(moments: list[dict]) -> dict | None:
    """La plus belle bataille ou le plus beau dépassement de la semaine (plutôt qu'un « rival ») :
    le moment d'action le mieux noté par la détection ; à égalité, celui du dernier tour, puis le plus long (durée entière,
    pas celle de l'extrait, la même pour toutes les longues batailles), puis le plus récent."""
    cands = [m for m in moments if m["type"] in TYPES_ACTION]
    dernier = lambda m: bool({"last_lap", "dernier_tour"} & set(m["tags"]))  # noqa: E731 - tags de l'événement, sinon du moment
    return max(cands, key=lambda m: (m["score"], dernier(m), m["full_duration_s"] or 0, m["date"] or ""), default=None)


def montage_semaine(moments: list[dict], action: dict | None) -> dict:
    """Les moments du montage de la semaine, dans l'ordre où les monter.

    L'action de la semaine d'abord, puis les mieux notés, avec : au plus
    MONTAGE_MAX_PAR_COURSE moments par course, un seul départ et au plus deux
    moments de chaque autre type (deux arrivées, deux batailles…), pas deux
    moments qui se chevauchent dans la même course, MONTAGE_MAX_S au total.
    Seuls les moments qu'une vidéo brute montre sont retenus."""
    pris: list[dict] = []
    total = 0.0
    ordre = ([action] if action else []) + sorted(moments, key=lambda m: -m["score"])
    for m in ordre:
        if m in pris or not m["video"] or len(pris) >= MONTAGE_MAX_MOMENTS:
            continue
        if total + m["duree_s"] > MONTAGE_MAX_S:
            continue
        if sum(1 for p in pris if p["course"] == m["course"]) >= MONTAGE_MAX_PAR_COURSE:
            continue
        if sum(1 for p in pris if p["type"] == m["type"]) >= MONTAGE_MAX_PAR_TYPE.get(m["type"], 2):
            continue
        if any(p["course"] == m["course"] and p["debut_s"] < m["fin_s"] and m["debut_s"] < p["fin_s"] for p in pris):
            continue
        pris.append(m)
        total += m["duree_s"]
    pris.sort(key=lambda m: (m["date"], m["course"], m["debut_s"]))
    return {"regles": {"max_moments": MONTAGE_MAX_MOMENTS, "max_s": MONTAGE_MAX_S, "max_par_course": MONTAGE_MAX_PAR_COURSE,
                       "max_par_type": {"defaut": 2, **MONTAGE_MAX_PAR_TYPE}},
            "duree_s": rounded(total, 1),
            "moments": [{**m, "ordre": i + 1, "action_de_la_semaine": m is action} for i, m in enumerate(pris)],
            "non_filmes": sum(1 for m in moments if not m["video"])}
