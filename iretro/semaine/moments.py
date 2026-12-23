"""Les moments de la semaine : l'action de la semaine et le montage."""
from __future__ import annotations

from ..actions import peak_of, rank, worth
from ..values import rounded
from .donnees import CourseSemaine
from .videos import fenetre_video

MONTAGE_MAX_MOMENTS = 10
MONTAGE_MAX_S = 180.0
MONTAGE_MAX_PAR_COURSE = 3
DUEL_MIN_S = 5.0   # côte à côte d'un duel ou d'un départ sans place gardée : plus court, il ne se passe rien (vu au Red Bull Ring, 23/12)


def _cordes(c: CourseSemaine) -> list[float]:
    """Les instants où je passe à la corde d'un virage, d'après l'analyse de performance ; aucun sans elle.
    Dans un virage, l'avancement est pris proportionnel au temps."""
    if c.analyse is None:
        return []
    part = {}
    for v in (c.analyse.get("decoupage") or {}).get("virages") or []:
        largeur = (v["fin_pct"] - v["debut_pct"]) % 1
        if v.get("apex_pct") is not None and largeur:
            part[v["id"]] = (v["apex_pct"] - v["debut_pct"]) % 1 / largeur
    return [p["debut_s"] + part[p["virage"]] * (p["fin_s"] - p["debut_s"]) for p in c.analyse.get("passages") or []
            if p["virage"] in part and p.get("debut_s") is not None and p.get("fin_s") is not None]


def tous_les_moments(courses: list[CourseSemaine]) -> list[dict]:
    """Mes belles actions de la semaine (`iretro.actions.rank`, d'après events.json), chacune avec ce
    qu'elle vaut (`places_won`, `side_by_side_s`), son extrait et la vidéo qui le montre. Un duel qui tourne mal
    juste après l'extrait (`ends_well`) n'en est pas une."""
    out = []
    for c in courses:
        for m in rank(c.evenements, _cordes(c)):
            if not m["ends_well"]:
                continue
            pic, (debut, fin) = peak_of(m), m["clip"]
            vids, a, b = fenetre_video(c.manifeste, debut, fin, pic)
            if not vids:   # une vidéo qui commence avec l'action, sans l'avance
                vids, a, b = fenetre_video(c.manifeste, max(debut, m["from_s"]), fin, pic)
            # une vidéo trop courte ne montre pas toute la remontée : seules comptent les places qu'on y voit
            hors_champ = sum(1 for t in m["won_s"] if not a <= t <= b)
            out.append({
                "id": f"{c.id}/{m['id']}", "course": c.id, "date": c.date, "moment": m["id"],
                "type": m["type"], "kind": m["kind"], "tour": m.get("lap"), "tags": m.get("tags") or [],
                "adversaire": (m.get("opponent") or {}).get("name"),
                "places_won": m["places_won"] - hors_champ, "side_by_side_s": m["side_by_side_s"],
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
    coûte une place, ni un duel ou un départ sans place gardée de moins de DUEL_MIN_S côte à
    côte, ni un moment qu'aucune vidéo brute ne montre."""
    pris: list[dict] = []
    total = 0.0
    for m in _du_plus_beau(moments):
        if not m["video"] or len(pris) >= MONTAGE_MAX_MOMENTS or (m["places_won"] < 0 and m is not action):
            continue
        if m["type"] in ("overtake", "battle", "start") and m["places_won"] == 0 and m["side_by_side_s"] < DUEL_MIN_S and m is not action:
            continue   # un résumé plus court vaut mieux qu'un extrait où il ne se passe rien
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
