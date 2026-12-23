"""Les moments de la semaine : l'action de la semaine et le montage."""
from __future__ import annotations

from ..actions import peak_of, rank, worth
from ..values import rounded
from .donnees import CourseSemaine
from .videos import fenetre_video

MONTAGE_MAX_MOMENTS = 10
MONTAGE_MAX_S = 180.0
MONTAGE_MAX_PAR_COURSE = 3


def tous_les_moments(courses: list[CourseSemaine]) -> list[dict]:
    """Mes belles actions de la semaine (`iretro.actions.rank`, d'après events.json), chacune avec ce
    qu'elle vaut (`places_won`, `side_by_side_s`), son extrait et la vidéo qui le montre."""
    out = []
    for c in courses:
        for m in rank(c.evenements):
            pic = peak_of(m)
            vids, a, b = fenetre_video(c.manifeste, *m["clip"], pic)
            out.append({
                "id": f"{c.id}/{m['id']}", "course": c.id, "date": c.date, "moment": m["id"],
                "type": m["type"], "kind": m["kind"], "tour": m.get("lap"), "tags": m.get("tags") or [],
                "adversaire": (m.get("opponent") or {}).get("name"),
                "places_won": m["places_won"], "side_by_side_s": m["side_by_side_s"],
                "debut_s": rounded(a), "fin_s": rounded(b), "duree_s": rounded(b - a), "pic_s": rounded(pic),
                "video": vids[0] if vids else None})
    return out


def _du_plus_beau(moments: list[dict]) -> list[dict]:
    """Les moments, le plus beau d'abord (`actions.worth`) ; à égalité, le plus récent."""
    return sorted(moments, key=lambda m: (*worth(m), m["date"] or "", m["debut_s"]), reverse=True)


def action_de_la_semaine(moments: list[dict]) -> dict | None:
    """Mon plus beau moment de la semaine, parmi ceux qu'une vidéo montre (à défaut, tous) : les places
    gagnées côte à côte et gardées, puis le temps côte à côte (demande de Quentin du 23/12 : une bataille
    où je reste derrière n'est pas le moment de la semaine)."""
    return next(iter(_du_plus_beau([m for m in moments if m["video"]] or moments)), None)


def montage_semaine(moments: list[dict], action: dict | None) -> dict:
    """Les moments du montage de la semaine, dans l'ordre où les monter : les plus beaux, l'action de la
    semaine en tête, avec au plus MONTAGE_MAX_PAR_COURSE moments par course, pas deux moments qui se
    chevauchent dans la même course, MONTAGE_MAX_MOMENTS et MONTAGE_MAX_S au total. Jamais un moment qui me
    coûte une place, ni un moment qu'aucune vidéo brute ne montre."""
    pris: list[dict] = []
    total = 0.0
    for m in _du_plus_beau(moments):
        if not m["video"] or len(pris) >= MONTAGE_MAX_MOMENTS or (m["places_won"] < 0 and m is not action):
            continue
        if total + m["duree_s"] > MONTAGE_MAX_S:
            continue
        if sum(1 for p in pris if p["course"] == m["course"]) >= MONTAGE_MAX_PAR_COURSE:
            continue
        if any(p["course"] == m["course"] and p["debut_s"] < m["fin_s"] and m["debut_s"] < p["fin_s"] for p in pris):
            continue
        pris.append(m)
        total += m["duree_s"]
    pris.sort(key=lambda m: (m["date"], m["course"], m["debut_s"]))
    return {"regles": {"max_moments": MONTAGE_MAX_MOMENTS, "max_s": MONTAGE_MAX_S, "max_par_course": MONTAGE_MAX_PAR_COURSE},
            "duree_s": rounded(total, 1),
            "moments": [{**m, "ordre": i + 1, "action_de_la_semaine": m is action} for i, m in enumerate(pris)],
            "non_filmes": sum(1 for m in moments if not m["video"])}
