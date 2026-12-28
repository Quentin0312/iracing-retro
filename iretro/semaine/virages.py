"""Les virages de la semaine : découpage commun aux courses, tous mes passages, carte colorée, moi face
aux autres pilotes, enchaînements."""
from __future__ import annotations

import statistics

from ..perf.analyse import point_threshold
from ..values import rounded
from .donnees import CourseSemaine
from .valeurs import mediane

SEUIL_COULEUR_S = 0.1        # en dessous de 0,1 s perdue par tour, un virage est vert quoi qu'il arrive
ORANGE, ROUGE = 0.3, 0.6     # part de la perte du pire virage à partir de laquelle on passe à l'orange, au rouge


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


def ecarts_aux_autres(courses: list[CourseSemaine], ok: set[str]) -> dict[str, list[tuple[str, dict]]]:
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
        rythme = mediane(e.get("ecart_a_rythme_egal_s") for _, e in ecarts.get(v["id"], []))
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


def comparaison_semaine(virages: list[dict], ecarts: dict[str, list[tuple[str, dict]]]) -> dict:
    """Mon temps dans chaque virage face aux pilotes de ma classe, sur la semaine.

    Reprend la comparaison de chaque course (analyse.json) : médiane des écarts
    sur les courses de la semaine, et le détail course par course."""
    lignes = []
    for v in virages:
        ps = [(cid, e) for cid, e in ecarts.get(v["id"], []) if e.get("ecart_s") is not None]
        best = min(((e["meilleur_classe_s"], e.get("meilleur_classe_pilote"), cid)
                    for cid, e in ecarts.get(v["id"], []) if e.get("meilleur_classe_s") is not None), default=None)
        peloton = mediane(e.get("peloton_median_s") for _, e in ps)
        lignes.append({
            "virage": v["id"], "courses": len(ps),
            "ecart_s": rounded(mediane(e["ecart_s"] for _, e in ps)),
            "ecart_a_rythme_egal_s": rounded(mediane(e.get("ecart_a_rythme_egal_s") for _, e in ps)),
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


def enchainements_semaine(courses: list[CourseSemaine], ok: set[str]) -> dict:
    """Mes enchaînements de virages consécutifs sur la semaine (calculés course par course par iretro.perf).

    Pour chaque suite : mon meilleur passage continu de la semaine (et où le
    revoir), ce qu'il perd face à la somme de mes meilleurs passages de la
    semaine dans ces virages, et la médiane sur les courses de l'écart aux
    pilotes de ma classe à rythme égal. Le meilleur enchaînement est celui où
    cet écart, en %, est le plus favorable ; sans comparaison possible, celui
    que j'enchaîne le mieux."""
    bests: dict[str, list[float]] = {}   # mon meilleur passage de chaque course, pris sur les mêmes tours que ses enchaînements
    par: dict[str, list[tuple[str, dict]]] = {}
    for c in courses:
        if c.id in ok:
            for s in c.analyse.get("virages") or []:
                if s.get("meilleur_s") is not None:
                    bests.setdefault(s["virage"], []).append(s["meilleur_s"])
            for e in (c.analyse.get("enchainements") or {}).get("liste") or []:
                par.setdefault(e["id"], []).append((c.id, e))
    liste = []
    for eid, es in par.items():
        virs = es[-1][1]["virages"]
        avec = [(cid, e) for cid, e in es if e.get("meilleur_s") is not None]
        best = min(avec, key=lambda x: x[1]["meilleur_s"], default=None)
        somme = rounded(sum(min(bests[v]) for v in virs)) if all(v in bests for v in virs) else None
        liste.append({
            "id": eid, "virages": virs, "courses": len(avec),
            "passages_propres": sum(e.get("passages_propres") or 0 for _, e in es),
            "meilleur_s": best[1]["meilleur_s"] if best else None,
            "meilleur_course": best[0] if best else None,
            "meilleur_tour_n": best[1].get("meilleur_tour_n") if best else None,
            "meilleur_passage": best[1].get("meilleur_passage") if best else None,
            "median_s": rounded(mediane(e.get("median_s") for _, e in es)),
            "somme_meilleurs_s": somme,
            "perte_enchainement_s": rounded(best[1]["meilleur_s"] - somme) if best and somme is not None else None,
            "ecart_a_rythme_egal_s": rounded(mediane(e.get("ecart_a_rythme_egal_s") for _, e in es)),
            "ecart_a_rythme_egal_pct": rounded(mediane(e.get("ecart_a_rythme_egal_pct") for _, e in es), 2),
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
