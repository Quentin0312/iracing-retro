"""Calculs du bilan d'une semaine de course (même circuit, même voiture).

Agrège les courses lues par donnees.py en un document versionné,
`semaine.json`, décrit dans docs/format-semaine.md : la carte des virages
colorés, tous mes passages dans chaque virage (du meilleur au pire, avec où les
revoir), la comparaison aux autres pilotes virage par virage, l'évolution
course après course, les zones de dépassement, les faits de la semaine (dont
l'action de la semaine) et la liste des moments pour le montage de la semaine.

Principes : les métriques viennent avec leur contexte, les incidents ne sont
qu'un contexte, rien ne dépend de l'iRating. Toutes les fonctions sont pures
(données en entrée, dictionnaires en sortie) : l'appli peut en appeler une
seule.
"""
from __future__ import annotations

import statistics
import time

from ..circuit import position_on_map
from ..perf.progression import progression as progression_courses
from ..perf.analyse import point_threshold, version_outil
from ..formats import SEMAINE, video_sources, videos_covering
from ..formats.events import shown_events
from ..values import rounded
from .donnees import CourseSemaine

FORMAT, VERSION = SEMAINE.name, SEMAINE.version   # format décrit dans iretro.formats

SEUIL_COULEUR_S = 0.1        # en dessous de 0,1 s perdue par tour, un virage est vert quoi qu'il arrive
ORANGE, ROUGE = 0.3, 0.6     # part de la perte du pire virage à partir de laquelle on passe à l'orange, au rouge
TYPES_ACTION = ("depassement_gagne", "bataille", "arrivee", "incident_evite")
TYPES_DEPASSEMENT = {"overtake": True, "overtaken": False}   # types d'events.json
FAUTES = ("mistake", "off_track", "incident")                # mes fautes (events.json)
MONTAGE_MAX_MOMENTS = 10
MONTAGE_MAX_S = 180.0
MONTAGE_MAX_PAR_COURSE = 3
MONTAGE_MAX_PAR_TYPE = {"depart": 1}     # et 2 pour les autres types, pour varier
MOMENT_LONG_S = 25.0         # un moment plus long est recentré sur son instant fort…
AVANT_PIC_S, APRES_PIC_S = 15.0, 10.0   # … de 15 s avant à 10 s après
MARGE_VIDEO_S = (8.0, 4.0)   # dépassement : si la vidéo ne couvre pas tout le moment, au moins ça autour du pic


def _fr(x, nd=1) -> str:
    """Nombre à la française : 0,4."""
    return f"{x:.{nd}f}".replace(".", ",")


def _chrono(s: float | None) -> str:
    if s is None:
        return "?"
    m, sec = divmod(s, 60)
    return f"{int(m)}:{sec:06.3f}".replace(".", ",") if m else f"{_fr(sec, 3)} s"


def _mediane(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


# ---------------------------------------------------------------- découpage commun

def _signature(virages: list[dict]) -> tuple:
    return tuple((v["id"], round(v["debut_pct"], 4), round(v["fin_pct"], 4)) for v in virages)


def decoupage_commun(courses: list[CourseSemaine], reference: dict | None) -> tuple[list[dict], set[str], list[str]]:
    """Les virages de la semaine et les courses dont l'analyse les utilise.

    Les virages doivent être les mêmes d'une course à l'autre pour être
    agrégés : la référence du circuit (circuits/<id>/decoupage.json) s'il y en
    a une, sinon le découpage de l'analyse la plus récente. Une course analysée
    avec un autre découpage reste dans l'évolution et les faits, pas dans les
    virages (à recalculer : python -m iretro.perf --tout)."""
    analysees = [c for c in courses if c.analyse]
    avert = [f"{c.id} : pas d'analyse de performance lisible (python -m iretro.perf)" for c in courses if not c.analyse]
    if not analysees:
        return [], set(), avert
    if reference and reference.get("virages"):
        ref = reference["virages"]
    else:
        ref = analysees[-1].analyse["decoupage"]["virages"]
    sig = _signature(ref)
    ok = set()
    cartes: dict[str, dict] = {}
    for c in analysees:
        vs = c.analyse["decoupage"]["virages"]
        if _signature(vs) == sig:
            ok.add(c.id)
            for v in vs:
                if v.get("carte"):
                    cartes[v["id"]] = v["carte"]      # le plus récent gagne
        else:
            avert.append(f"{c.id} : analysée avec un autre découpage en virages, laissée hors des virages "
                         "(recalculer avec python -m iretro.perf --tout)")
    virages = [{k: v.get(k) for k in ("id", "nom", "debut_pct", "fin_pct", "apex_pct", "vitesse_apex_kmh")}
               | {"carte": cartes.get(v["id"]) or v.get("carte")} for v in ref]
    return virages, ok, avert


# ---------------------------------------------------------------- passages et carte des virages

def passages_par_virage(courses: list[CourseSemaine], ok: set[str], virages: list[dict]) -> dict[str, list[dict]]:
    """Tous mes passages de la semaine dans chaque virage, du meilleur au pire.

    Les passages propres d'abord (triés par temps), puis les autres (départ,
    sortie de piste), qui ne comptent dans aucune statistique. Un passage par
    les stands n'en est pas un : son temps est celui de l'arrêt."""
    out: dict[str, list[dict]] = {v["id"]: [] for v in virages}
    for c in courses:
        if c.id not in ok:
            continue
        for p in c.analyse.get("passages") or []:
            if p.get("virage") not in out or p.get("temps_s") is None or p.get("stand"):
                continue
            out[p["virage"]].append({
                "id": f"{c.id}/{p['id']}", "course": c.id, "date": c.date, "tour": p["tour"],
                "temps_s": p["temps_s"], "vitesse_min_kmh": p.get("vitesse_min_kmh"), "propre": bool(p.get("propre")),
                "hors_piste": bool(p.get("hors_piste")), "stand": bool(p.get("stand")),
                "debut_s": p.get("debut_s"), "fin_s": p.get("fin_s"), "videos": p.get("videos") or []})
    for ps in out.values():
        ps.sort(key=lambda p: (not p["propre"], p["temps_s"]))
        propres = [p for p in ps if p["propre"]]
        best = propres[0]["temps_s"] if propres else None
        for i, p in enumerate(ps):
            p["rang"] = i + 1 if p["propre"] else None
            p["ecart_meilleur_s"] = rounded(p["temps_s"] - best) if best is not None else None
    return out


def _ecarts_aux_autres(courses: list[CourseSemaine], ok: set[str]) -> dict[str, list[tuple[str, dict]]]:
    par: dict[str, list[tuple[str, dict]]] = {}
    for c in courses:
        if c.id not in ok:
            continue
        for e in (c.analyse.get("comparaison") or {}).get("virages") or []:
            par.setdefault(e["virage"], []).append((c.id, e))
    return par


def carte_des_virages(virages: list[dict], passages: dict[str, list[dict]],
                      ecarts: dict[str, list[tuple[str, dict]]]) -> list[dict]:
    """Chaque virage avec mes chiffres de la semaine et sa couleur.

    `perte_par_tour_s` = ce que je perds en moyenne par tour face à mon
    meilleur passage de la semaine (régularité) + ce que je perds face aux
    pilotes de ma classe à rythme égal, s'il est positif (vitesse). Vert : je
    suis régulier et dans le rythme ; rouge : là où je perds le plus."""
    out = []
    for v in virages:
        temps = [p["temps_s"] for p in passages[v["id"]] if p["propre"]]
        vmin = [p["vitesse_min_kmh"] for p in passages[v["id"]] if p["propre"] and p["vitesse_min_kmh"] is not None]
        rythme = _mediane(e.get("ecart_a_rythme_egal_s") for _, e in ecarts.get(v["id"], []))
        perte_moy = statistics.fmean(temps) - min(temps) if temps else None
        perte = perte_moy + max(0.0, rythme or 0.0) if perte_moy is not None else None
        propres = [p for p in passages[v["id"]] if p["propre"]]
        out.append({**v, "passages_propres": len(temps), "meilleur_s": rounded(min(temps)) if temps else None,
                    "median_s": rounded(statistics.median(temps)) if temps else None,
                    "regularite_s": rounded(statistics.stdev(temps)) if len(temps) >= 2 else None,
                    "vitesse_min_mediane_kmh": rounded(statistics.median(vmin), 1) if vmin else None,
                    "perte_moyenne_s": rounded(perte_moy), "ecart_a_rythme_egal_s": rounded(rythme),
                    "perte_par_tour_s": rounded(perte),
                    "meilleur_passage": propres[0]["id"] if propres else None,
                    "pire_passage": propres[-1]["id"] if len(propres) >= 2 else None})
    pire = max((e["perte_par_tour_s"] for e in out if e["perte_par_tour_s"] is not None), default=None)
    for e in out:
        p = e["perte_par_tour_s"]
        if p is None or not pire:
            e["intensite"], e["couleur"] = None, None
            continue
        e["intensite"] = rounded(p / pire, 2)
        e["couleur"] = ("vert" if p < SEUIL_COULEUR_S or e["intensite"] < ORANGE
                        else "rouge" if e["intensite"] >= ROUGE else "orange")
    return out


# ---------------------------------------------------------------- moi face aux autres

def comparaison_semaine(virages: list[dict], ecarts: dict[str, list[tuple[str, dict]]]) -> dict:
    """Mon temps dans chaque virage face aux pilotes de ma classe, sur la semaine.

    Reprend la comparaison de chaque course (analyse.json) : médiane des écarts
    sur les courses de la semaine, et le détail course par course."""
    lignes = []
    for v in virages:
        ps = [(cid, e) for cid, e in ecarts.get(v["id"], []) if e.get("ecart_s") is not None]
        best = min(((e["meilleur_classe_s"], e.get("meilleur_classe_pilote"), cid)
                    for cid, e in ecarts.get(v["id"], []) if e.get("meilleur_classe_s") is not None), default=None)
        peloton = _mediane(e.get("peloton_median_s") for _, e in ps)
        lignes.append({
            "virage": v["id"], "courses": len(ps),
            "ecart_s": rounded(_mediane(e["ecart_s"] for _, e in ps)),
            "ecart_a_rythme_egal_s": rounded(_mediane(e.get("ecart_a_rythme_egal_s") for _, e in ps)),
            "peloton_median_s": rounded(peloton),
            "plus_rapide_que": rounded(statistics.fmean(e["plus_rapide_que"] for _, e in ps
                                                   if e.get("plus_rapide_que") is not None), 1)
            if any(e.get("plus_rapide_que") is not None for _, e in ps) else None,
            "meilleur_semaine_s": best[0] if best else None, "meilleur_semaine_pilote": best[1] if best else None,
            "meilleur_semaine_course": best[2] if best else None,
            "par_course": [{"course": cid, "ecart_s": e["ecart_s"], "ecart_a_rythme_egal_s": e.get("ecart_a_rythme_egal_s"),
                            "rang": e.get("rang"), "pilotes_compares": e.get("pilotes_compares")} for cid, e in ps],
        })

    def seuil(e):
        return point_threshold(e["peloton_median_s"])

    tri = sorted((e for e in lignes if e["ecart_a_rythme_egal_s"] is not None), key=lambda e: e["ecart_a_rythme_egal_s"])
    return {
        "reference": "pilotes de ma classe, médiane sur les courses de la semaine des écarts de chaque course",
        "virages": lignes,
        "points_forts": [e["virage"] for e in tri[:3] if e["ecart_a_rythme_egal_s"] <= -seuil(e)],
        "points_faibles": [e["virage"] for e in reversed(tri[-3:]) if e["ecart_a_rythme_egal_s"] >= seuil(e)],
    }


# ---------------------------------------------------------------- enchaînements de virages

def enchainements_semaine(courses: list[CourseSemaine], ok: set[str], carte: list[dict]) -> dict:
    """Mes enchaînements de virages consécutifs sur la semaine (calculés course par course par iretro.perf).

    Pour chaque suite : mon meilleur passage continu de la semaine (et où le
    revoir), ce qu'il perd face à la somme de mes meilleurs passages de la
    semaine dans ces virages, et la médiane sur les courses de l'écart aux
    pilotes de ma classe à rythme égal. Le meilleur enchaînement est celui où
    cet écart, en %, est le plus favorable ; sans comparaison possible, celui
    que j'enchaîne le mieux."""
    meilleurs_virages = {v["id"]: v["meilleur_s"] for v in carte}
    par: dict[str, list[tuple[str, dict]]] = {}
    for c in courses:
        if c.id in ok:
            for e in (c.analyse.get("enchainements") or {}).get("liste") or []:
                par.setdefault(e["id"], []).append((c.id, e))
    liste = []
    for eid, es in par.items():
        virs = es[-1][1]["virages"]
        avec = [(cid, e) for cid, e in es if e.get("meilleur_s") is not None]
        best = min(avec, key=lambda x: x[1]["meilleur_s"], default=None)
        somme = [meilleurs_virages.get(v) for v in virs]
        somme = rounded(sum(somme)) if None not in somme else None
        liste.append({
            "id": eid, "virages": virs, "courses": len(avec),
            "passages_propres": sum(e.get("passages_propres") or 0 for _, e in es),
            "meilleur_s": best[1]["meilleur_s"] if best else None,
            "meilleur_course": best[0] if best else None,
            "meilleur_tour_n": best[1].get("meilleur_tour_n") if best else None,
            "meilleur_passage": best[1].get("meilleur_passage") if best else None,
            "median_s": rounded(_mediane(e.get("median_s") for _, e in es)),
            "somme_meilleurs_s": somme,
            "perte_enchainement_s": rounded(best[1]["meilleur_s"] - somme) if best and somme is not None else None,
            "ecart_a_rythme_egal_s": rounded(_mediane(e.get("ecart_a_rythme_egal_s") for _, e in es)),
            "ecart_a_rythme_egal_pct": rounded(_mediane(e.get("ecart_a_rythme_egal_pct") for _, e in es), 2),
        })
    compares = [e for e in liste if e["ecart_a_rythme_egal_pct"] is not None]
    if compares:
        cle = lambda e: e["ecart_a_rythme_egal_pct"]                     # noqa: E731
        critere = "écart aux pilotes de ma classe à rythme égal, en %, médiane des courses"
    else:
        compares = [e for e in liste if e["perte_enchainement_s"] is not None and e["somme_meilleurs_s"]]
        cle = lambda e: e["perte_enchainement_s"] / e["somme_meilleurs_s"]  # noqa: E731
        critere = "perte d'enchaînement face à mes meilleurs passages de la semaine, en %"
    meilleur = min(compares, key=cle, default=None)
    pire = max(compares, key=cle, default=None)
    return {"critere": critere, "meilleur": meilleur["id"] if meilleur else None,
            "a_travailler": pire["id"] if pire and pire is not meilleur else None, "liste": liste}


# ---------------------------------------------------------------- course après course

def _ma_voiture(m: dict) -> dict:
    idx = (m.get("pilote") or {}).get("car_idx")
    return next((v for v in m.get("voitures") or [] if v.get("car_idx") == idx), {})


def evolution(courses: list[CourseSemaine]) -> dict:
    """Chaque course de la semaine, dans l'ordre, avec le contexte qui explique ses chiffres."""
    lignes = []
    for c in courses:
        best_n = (_ma_voiture(c.manifeste).get("resume") or {}).get("meilleur_tour_n")
        m, a = c.manifeste, (c.analyse or {}).get("resume") or {}
        r, cond, plateau = m.get("resultat") or {}, m.get("conditions") or {}, m.get("plateau") or {}
        moi = _ma_voiture(m)
        autres = [v.get("incidents") for v in m.get("voitures") or [] if v is not moi]
        reg, moy = r.get("regularite_s"), r.get("tour_moyen_s")
        lignes.append({
            "course": c.id, "date": c.date, "grille": r.get("grille"), "arrivee": r.get("arrivee"),
            "tours_propres": (moi.get("resume") or {}).get("tours_propres"),
            "meilleur_tour_s": r.get("meilleur_tour_s"), "tour_moyen_s": moy, "regularite_s": reg,
            "best_lap_n": best_n, "best_lap_videos": _video_tour(c, best_n) if best_n is not None else [],
            "regularite_pct": rounded(100 * reg / moy, 2) if reg is not None and moy else None,
            "tour_theorique_s": a.get("tour_theorique_s") or r.get("tour_theorique_s"),
            "gain_theorique_s": a.get("gain_theorique_s"),
            "ecart_meilleur_tour_s": r.get("ecart_meilleur_tour_s"), "ecart_meilleur_tour_pct": r.get("ecart_meilleur_tour_pct"),
            "ecart_tour_moyen_s": r.get("ecart_tour_moyen_s"), "ecart_tour_moyen_pct": r.get("ecart_tour_moyen_pct"),
            "contexte": {
                "meilleur_tour_course_s": r.get("meilleur_tour_course_s"), "partants": plateau.get("partants"),
                "sof_estime": plateau.get("sof_estime"),
                "piste_c": cond.get("piste_moyenne_c") if cond.get("piste_moyenne_c") is not None else cond.get("piste_c"),
                "air_c": cond.get("air_moyen_c") if cond.get("air_moyen_c") is not None else cond.get("air_c"),
                "mes_incidents": r.get("incidents"),
                "incidents_autres": sum(x for x in autres if x is not None) if any(x is not None for x in autres) else None,
            },
        })
    meilleurs = [(e["meilleur_tour_s"], e["course"]) for e in lignes if e["meilleur_tour_s"]]
    tendance = None
    if meilleurs:
        premier = lignes[0]
        best = min(meilleurs)
        tendance = {
            "meilleur_tour_premiere_s": premier["meilleur_tour_s"], "meilleur_tour_semaine_s": best[0],
            "meilleur_tour_course": best[1],
            "gain_s": rounded(premier["meilleur_tour_s"] - best[0]) if premier["meilleur_tour_s"] else None,
            "ecart_meilleur_pct_premiere": premier["ecart_meilleur_tour_pct"],
            "ecart_meilleur_pct_derniere": lignes[-1]["ecart_meilleur_tour_pct"],
            "regularite_premiere_s": premier["regularite_s"], "regularite_derniere_s": lignes[-1]["regularite_s"],
        }
    return {"courses": lignes, "tendance": tendance}


# ---------------------------------------------------------------- vidéos d'un moment

def fenetre_video(manifeste: dict, debut: float, fin: float, pic: float | None = None
                  ) -> tuple[list[dict], float, float]:
    """Vidéos brutes qui montrent [debut, fin] en entier, clips d'abord (ils ont
    les meilleures caméras). À défaut, celles qui montrent au moins la fenêtre
    autour de l'instant fort `pic` (MARGE_VIDEO_S) : la fenêtre renvoyée est
    alors réduite à celle-là. `peak_video_s` : où tombe cet instant dans la vidéo."""
    sources = [s for s in video_sources(manifeste) if s["fin"] > s["debut"]]
    vids = videos_covering(sources, debut, fin)
    if not vids and pic is not None:
        a, b = max(debut, pic - MARGE_VIDEO_S[0]), min(fin, pic + MARGE_VIDEO_S[1])
        vids = videos_covering(sources, a, b)
        if vids:
            debut, fin = a, b
    if pic is not None:
        vids = [{**v, "peak_video_s": rounded(v["debut_video_s"] + pic - debut)} for v in vids]
    return sorted(vids, key=lambda v: v["source"] != "clip"), debut, fin


def videos_moment(manifeste: dict, debut: float, fin: float, pic: float | None = None) -> list[dict]:
    return fenetre_video(manifeste, debut, fin, pic)[0]


# ---------------------------------------------------------------- zones de dépassement

def _localiser(c: CourseSemaine, ok: set[str], t: float, virages: list[dict]) -> tuple[str | None, float | None]:
    """Virage et avancement sur le tour où était ma voiture à l'instant t."""
    if c.id not in ok:
        return None, None
    bornes = {v["id"]: (v["debut_pct"], v["fin_pct"]) for v in virages}
    for p in c.analyse.get("passages") or []:
        a, b = p.get("debut_s"), p.get("fin_s")
        if a is not None and b is not None and a <= t < b and p["virage"] in bornes:
            d, f = bornes[p["virage"]]
            return p["virage"], rounded(d + (t - a) / (b - a) * (f - d), 4)
    return None, None


def _placer(c: CourseSemaine, ok: set[str], t: float, virages: list[dict]) -> tuple[str | None, float | None, dict | None]:
    """Virage, avancement et point de la carte (x, y) où était ma voiture à l'instant t."""
    virage, pct = _localiser(c, ok, t, virages)
    xy = position_on_map(c.circuit, pct) if c.circuit and pct is not None else None
    if xy is None and virage:
        xy0 = next((v["carte"] for v in virages if v["id"] == virage), None)
        xy = (xy0["x"], xy0["y"]) if xy0 else None
    return virage, pct, ({"x": round(xy[0], 1), "y": round(xy[1], 1)} if xy else None)


def _pic(mo: dict) -> float | None:
    return mo.get("peak_s") if mo.get("peak_s") is not None else mo.get("start_s")


def _esquive(e: dict, par_id: dict[str, dict]) -> bool:
    """Je passe une voiture dont j'ai évité l'incident : mon dépassement est la conséquence d'un
    incident évité, ou j'ai réagi à sa perte de contrôle sans la toucher, ou ma réaction n'a pas pu
    être mesurée (events.json, règles 1 et 2, écart N°20 ; avec un contact, c'est mon incident)."""
    if e.get("kind") != "overtake":
        return False
    cause = par_id.get(e.get("part_of") or "")
    return (cause is not None and cause.get("kind") == "avoidance") \
        or (e.get("counted") is False and e.get("my_reaction") in ("reaction", None))


def _evenement_du_moment(mo: dict, evenements: list[dict]) -> dict:
    """L'événement d'events.json d'un moment de course.json : même adversaire, instant fort à moins
    d'une seconde (les numéros des moments du résumé, fixés à la capture, ne suivent pas forcément
    ceux d'events.json). {} s'il n'y en a pas."""
    pic, adv = _pic(mo), (mo.get("opponent") or {}).get("car_idx")
    if pic is None:
        return {}
    proches = [e for e in evenements if _pic(e) is not None and abs(_pic(e) - pic) <= 1.0
               and (e.get("opponent") or {}).get("car_idx") == adv]
    return min(proches, key=lambda e: abs(_pic(e) - pic), default={})


def zones_de_depassement(courses: list[CourseSemaine], ok: set[str], virages: list[dict]) -> dict:
    """Là où j'ai dépassé et été dépassé, placé sur la carte (virage et point du tour), d'après les
    événements de chaque course (`events.json`), seule source : rien n'est détecté ici.

    Chaque dépassement garde ce qu'en dit la brique des événements : `part_of` (l'événement dont il
    est la conséquence : mon incident, l'incident que j'évite), `counted` (compte-t-il comme un
    dépassement), `my_reaction`, `tags`, et `avoided_incident` : je double une voiture dont j'ai
    évité l'incident. Les totaux ne comptent que les dépassements qui comptent (`counted`)."""
    liste = []
    for c in courses:
        evenements = shown_events(c.evenements)
        par_id = {e["id"]: e for e in evenements}
        clips = [k for k in c.manifeste.get("clips") or [] if k.get("debut_s") is not None and k.get("fin_s") is not None]
        for e in evenements:
            if e.get("kind") not in TYPES_DEPASSEMENT:
                continue
            pic = _pic(e)
            virage, pct, carte = _placer(c, ok, pic, virages)
            liste.append({
                "id": f"{c.id}/{e['id']}", "course": c.id, "date": c.date, "gagne": TYPES_DEPASSEMENT[e["kind"]],
                "tour": e.get("lap"), "t_s": pic, "virage": virage, "pct": pct, "carte": carte,
                "adversaire": (e.get("opponent") or {}).get("name"), "position_avant": e.get("position_before"),
                "position_apres": e.get("position_after"), "score": e.get("score"),
                "retenu": any(k["debut_s"] <= pic <= k["fin_s"] for k in clips) if pic is not None else False,
                "tags": list(e.get("tags") or []), "part_of": e["part_of"], "counted": e.get("counted"),
                "my_reaction": e.get("my_reaction"), "avoided_incident": _esquive(e, par_id),
                "videos": videos_moment(c.manifeste, e.get("start_s", pic), e.get("end_s", pic), pic)})
    compte = [d for d in liste if d["counted"] is not False]
    par_virage = []
    for v in virages:
        g = sum(1 for d in compte if d["virage"] == v["id"] and d["gagne"])
        p = sum(1 for d in compte if d["virage"] == v["id"] and not d["gagne"])
        par_virage.append({"virage": v["id"], "gagnes": g, "perdus": p})
    return {"gagnes": sum(d["gagne"] for d in compte), "perdus": sum(not d["gagne"] for d in compte),
            "non_places": sum(d["virage"] is None for d in liste), "virages": par_virage, "liste": liste}


def mes_erreurs(courses: list[CourseSemaine], ok: set[str], virages: list[dict]) -> dict:
    """Mes erreurs, sorties de piste et incidents de la semaine (`events.json`, vocabulaire du 20/12),
    placés sur la carte là où ma voiture était quand j'ai perdu le contrôle. Les champs reprennent
    ceux des moments de Une course (`kind`, `part_of`, places avant et après conséquences comprises),
    pour que l'appli les dise de la même façon."""
    out = []
    for c in courses:
        for e in shown_events(c.evenements):
            if e.get("kind") not in FAUTES or e.get("start_s") is None:
                continue
            pic = _pic(e)
            corner, progress, xy = _placer(c, ok, pic, virages)
            out.append({
                "id": f"{c.id}/{e['id']}", "race": c.id, "date": c.date, "kind": e["kind"], "lap": e.get("lap"),
                "start_s": e.get("start_s"), "end_s": e.get("end_s"), "peak_s": pic,
                "corner": corner, "progress": progress, "map": xy,
                "opponent": (e.get("opponent") or {}).get("name"), "tags": list(e.get("tags") or []),
                "position_before": e.get("position_before"), "position_after": e.get("position_after"),
                "part_of": f"{c.id}/{e['part_of']}" if e["part_of"] else None,
                "time_lost_s": e.get("time_lost_s"),
                "videos": videos_moment(c.manifeste, e["start_s"], e.get("end_s", pic), pic)})
    return {"list": out}


# ---------------------------------------------------------------- moments (action, montage)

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
            e = _evenement_du_moment(mo, evenements)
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


# ---------------------------------------------------------------- faits de la semaine

def _video_tour(c: CourseSemaine, n: int) -> list[dict]:
    tr = next((t for t in _ma_voiture(c.manifeste).get("tours") or [] if t.get("n") == n), None)
    if not tr or tr.get("debut_s") is None or tr.get("fin_s") is None:
        return []
    return videos_moment(c.manifeste, tr["debut_s"], tr["fin_s"])


def faits(courses: list[CourseSemaine], carte: list[dict], comparaison: dict, evo: dict,
          depassements: dict, action: dict | None, longueur_m: float | None,
          ench: dict | None = None, prog: dict | None = None) -> list[dict]:
    """Les faits marquants de la semaine : une phrase, les valeurs dont elle est tirée, et de quoi la revoir."""
    out = []
    tours = 0
    temps = 0.0
    for c in courses:
        moi = _ma_voiture(c.manifeste)
        trs = [t for t in moi.get("tours") or [] if t.get("temps_s")]
        tours += len(trs)
        temps += sum(t["temps_s"] for t in trs)
    km = tours * longueur_m / 1000 if longueur_m else None
    texte = f"{tours} tours" + (f", {round(km)} km" if km else "") + \
            f" en {len(courses)} course{'s' if len(courses) > 1 else ''}"
    out.append({"id": "volume", "titre": "La semaine en chiffres", "texte": texte,
                "valeurs": {"courses": len(courses), "tours": tours, "km": rounded(km, 1), "temps_en_piste_s": rounded(temps, 1)}})

    # meilleur tour
    best = None
    for c in courses:
        moi = _ma_voiture(c.manifeste)
        for t in moi.get("tours") or []:
            v = t.get("temps_officiel_s") or t.get("temps_s")
            if t.get("propre") and v and (best is None or v < best[0]):
                best = (v, c, t["n"])
    if best:
        v, c, n = best
        r = c.manifeste.get("resultat") or {}
        ctx = f", à {_fr(r['ecart_meilleur_tour_pct'], 2)} % du meilleur de la course" \
            if r.get("ecart_meilleur_tour_pct") is not None and r.get("meilleur_tour_s") == v else ""
        out.append({"id": "meilleur_tour", "titre": "Meilleur tour de la semaine",
                    "texte": f"{_chrono(v)} au tour {n} ({c.date[:10]}){ctx}.",
                    "valeurs": {"temps_s": v, "course": c.id, "tour": n},
                    "contexte": {"meilleur_tour_course_s": r.get("meilleur_tour_course_s"),
                                 "partants": (c.manifeste.get("plateau") or {}).get("partants")},
                    "videos": _video_tour(c, n)})

    t = evo.get("tendance")
    if t and len(courses) >= 2 and t.get("gain_s") is not None:
        texte = (f"Tu as gagné {_fr(t['gain_s'], 2)} s sur ton meilleur tour depuis ta première course de la semaine."
                 if t["gain_s"] > 0 else "Ton meilleur tour de la semaine date de ta première course.")
        out.append({"id": "progression", "titre": "Progression", "texte": texte, "valeurs": t})

    # course la plus propre : incidents (contexte) puis sorties de piste
    if len(courses) >= 2:
        def salete(c):
            moi = _ma_voiture(c.manifeste)
            inc = (c.manifeste.get("resultat") or {}).get("incidents")
            # sortie de piste : celle notée par iRacing quand son verdict est là, sinon le relevé du replay
            hors = sum(1 for tr in moi.get("tours") or []
                       if ("off_track" in tr["incident_events"] if tr.get("incident_events") is not None
                           else tr.get("hors_piste")))
            return (inc if inc is not None else 99, hors), inc, hors
        propre = min(courses, key=lambda c: salete(c)[0])
        _, inc, hors = salete(propre)
        bouts = ([f"{inc} incident{'s' if inc and inc > 1 else ''}"] if inc is not None else []) + \
                [f"{hors} tour{'s' if hors > 1 else ''} avec sortie de piste"]
        out.append({"id": "course_la_plus_propre", "titre": "Ta course la plus propre",
                    "texte": f"{propre.date[:10]} : " + ", ".join(bouts) + ".",
                    "valeurs": {"course": propre.id, "incidents": inc, "tours_hors_piste": hors}})

    notes = [e for e in carte if e["perte_par_tour_s"] is not None]
    if notes:
        pire = max(notes, key=lambda e: e["perte_par_tour_s"])
        detail = f" dont {_fr(pire['ecart_a_rythme_egal_s'], 2)} s face aux pilotes de ton rythme" \
            if (pire["ecart_a_rythme_egal_s"] or 0) > 0 else ""
        out.append({"id": "pire_virage", "titre": "Ton pire virage",
                    "texte": f"{pire['nom'] or pire['id']} : {_fr(pire['perte_par_tour_s'], 2)} s perdues par tour{detail}.",
                    "valeurs": {"virage": pire["id"], "perte_par_tour_s": pire["perte_par_tour_s"],
                                "perte_moyenne_s": pire["perte_moyenne_s"],
                                "ecart_a_rythme_egal_s": pire["ecart_a_rythme_egal_s"]},
                    "contexte": {"passages_propres": pire["passages_propres"]}})
    if comparaison["points_forts"]:
        vid = comparaison["points_forts"][0]
        e = next(x for x in comparaison["virages"] if x["virage"] == vid)
        nom = next((v["nom"] for v in carte if v["id"] == vid), None) or vid
        out.append({"id": "meilleur_virage", "titre": "Ton meilleur virage",
                    "texte": f"{nom} : tu reprends {_fr(-e['ecart_a_rythme_egal_s'], 2)} s par tour aux pilotes de ton rythme.",
                    "valeurs": {"virage": vid, "ecart_a_rythme_egal_s": e["ecart_a_rythme_egal_s"],
                                "plus_rapide_que": e["plus_rapide_que"]},
                    "contexte": {"courses": e["courses"]}})

    noms = {v["id"]: v["nom"] or v["id"] for v in carte}
    if ench and ench["meilleur"]:
        e = next(x for x in ench["liste"] if x["id"] == ench["meilleur"])
        suite = " → ".join(noms.get(v, v) for v in e["virages"])
        if e["ecart_a_rythme_egal_s"] is not None and e["ecart_a_rythme_egal_s"] < 0:
            texte = f"{suite} : tu y reprends {_fr(-e['ecart_a_rythme_egal_s'], 2)} s par tour aux pilotes de ton rythme."
        else:
            texte = f"{suite} : ton meilleur passage continu, {_chrono(e['meilleur_s'])}, " \
                    f"n'est qu'à {_fr(e['perte_enchainement_s'] or 0, 2)} s de tes meilleurs passages mis bout à bout."
        out.append({"id": "meilleur_enchainement", "titre": "Ton meilleur enchaînement", "texte": texte,
                    "valeurs": {k: e[k] for k in ("id", "virages", "meilleur_s", "somme_meilleurs_s",
                                                   "perte_enchainement_s", "ecart_a_rythme_egal_s",
                                                   "ecart_a_rythme_egal_pct", "meilleur_course", "meilleur_tour_n")},
                    "contexte": {"courses": e["courses"], "critere": ench["critere"]},
                    "videos": (e.get("meilleur_passage") or {}).get("videos") or []})
    if prog and len(prog["courses"]) >= 2 and prog.get("plus_grand_progres"):
        v = next(x for x in prog["virages"] if x["virage"] == prog["plus_grand_progres"])
        out.append({"id": "virage_en_progres", "titre": "Le virage où tu as le plus progressé",
                    "texte": f"{noms.get(v['virage'], v['virage'])} : {_fr(v['gain_s'], 2)} s gagnées sur ton passage "
                             "médian entre ta première et ta dernière course.",
                    "valeurs": {"virage": v["virage"], "gain_s": v["gain_s"],
                                "tendance_s_par_course": v["tendance_s_par_course"]},
                    "contexte": {"courses": len(prog["courses"])}})

    places = [(c.manifeste.get("resultat") or {}).get("places_gagnees") for c in courses]
    places = [p for p in places if p is not None]
    if places or depassements["liste"]:
        out.append({"id": "places", "titre": "En piste",
                    "texte": f"{depassements['gagnes']} dépassement{'s' if depassements['gagnes'] > 1 else ''} réussi"
                             f"{'s' if depassements['gagnes'] > 1 else ''}, {depassements['perdus']} subi"
                             f"{'s' if depassements['perdus'] > 1 else ''}"
                             + (f", {sum(places):+d} place{'s' if abs(sum(places)) > 1 else ''} de la grille à l'arrivée"
                                if places else "") + ".",
                    "valeurs": {"depassements_gagnes": depassements["gagnes"], "depassements_perdus": depassements["perdus"],
                                "places_gagnees": sum(places) if places else None}})

    if action:
        out.append({"id": "action_de_la_semaine", "titre": "L'action de la semaine",
                    "texte": action["description"] or action["label"] or action["type"],
                    "valeurs": {"moment": action["id"], "type": action["type"], "score": action["score"],
                                "course": action["course"]},
                    "videos": [action["video"]] if action["video"] else []})
    return out


# ---------------------------------------------------------------- document complet

def bilan(cle: str, courses: list[CourseSemaine], reference: dict | None = None,
          chemin_reference: str | None = None) -> dict:
    """Le bilan complet de la semaine `cle` (courses de la plus ancienne à la plus récente)."""
    if not courses:
        raise ValueError(f"aucune course pour la semaine {cle}")
    der = courses[-1].manifeste
    virages, ok, avert = decoupage_commun(courses, reference)
    passages = passages_par_virage(courses, ok, virages)
    ecarts = _ecarts_aux_autres(courses, ok)
    carte = carte_des_virages(virages, passages, ecarts)
    cmp_ = comparaison_semaine(virages, ecarts)
    evo = evolution(courses)
    ench = enchainements_semaine(courses, ok, carte)
    prog = progression_courses([c.analyse for c in courses if c.id in ok])
    dep = zones_de_depassement(courses, ok, virages)
    moments = tous_les_moments(courses)
    action = action_de_la_semaine(moments)
    circuit, voiture, serie = der.get("circuit") or {}, der.get("voiture") or {}, der.get("serie") or {}
    trace = next((c for c in reversed(courses) if c.circuit), None)
    return {
        "format": FORMAT, "version": VERSION, "cle": cle,
        "calcul": {"le": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "outil": version_outil(),
                   "courses": [{"id": c.id, "date": c.date, "analyse": c.analyse is not None, "virages": c.id in ok}
                               for c in courses]},
        "semaine": {"saison_id": serie.get("saison_id"), "semaine": serie.get("semaine"), "serie_id": serie.get("id"),
                    "categorie": serie.get("categorie"),
                    "circuit": {k: circuit.get(k) for k in ("id", "nom_affiche", "configuration", "longueur_m")},
                    "voiture": {k: voiture.get(k) for k in ("id", "nom", "classe")},
                    "du": courses[0].date, "au": courses[-1].date, "nb_courses": len(courses)},
        "avertissements": avert,
        "carte": {"trace": f"courses/{trace.id}/circuit.json" if trace else None,
                  "decoupage": chemin_reference if reference else None, "virages": carte},
        "passages": passages,
        "comparaison": cmp_,
        "evolution": evo,
        "progression": prog,
        "enchainements": ench,
        "depassements": dep,
        "mistakes": mes_erreurs(courses, ok, virages),
        "faits": faits(courses, carte, cmp_, evo, dep, action, circuit.get("longueur_m"), ench, prog),
        "action_de_la_semaine": action,
        "montage": montage_semaine(moments, action),
    }
