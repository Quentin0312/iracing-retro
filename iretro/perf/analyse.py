"""Calculs de l'analyse de performance d'une course.

À partir des données extraites (voir donnees.py) et du découpage en virages
(decoupage.py) : chaque passage de chaque voiture dans chaque virage, puis
mes temps par virage et par tour, ma régularité, et la
comparaison virage par virage aux autres pilotes de ma classe (où je gagne,
où je perds). Le résultat est un document versionné, `analyse.json`, décrit
dans docs/format-analyse.md.
"""
from __future__ import annotations

import statistics
import time

from ..circuit import position_on_map
from .donnees import HORS_PISTE, SURFACES_STAND, Course, Voiture, instants

from ..formats import ANALYSE, video_sources, videos_covering
from ..iracing_laps import counted_between
from ..track_state import TrackState
from ..version import code_version
from ..values import rounded

FORMAT = ANALYSE.name
VERSION = ANALYSE.version   # historique des versions : iretro/formats/analyse.py
LOST_CONTROL_SHARE = 0.5   # vitesse mini sous la moitié de l'habituelle dans ce virage : perte de contrôle, pas un passage
PASSAGES_MIN = 2           # passages propres minimum pour juger un pilote dans un virage
SEUIL_POINT_S = 0.1        # point fort ou faible : au moins 0,1 s d'écart à rythme égal…
SEUIL_POINT_PCT = 2.0      # … et au moins 2 % du temps du virage
LONGUEURS_ENCHAINEMENT = (2, 3)   # enchaînements de 2 et 3 virages consécutifs


# ---------------------------------------------------------------- passages

def passages_voiture(course: Course, v: Voiture, virages: list[dict]) -> dict[int, list[dict]]:
    """Passages de la voiture : {numéro du tour: [un passage par virage]}."""
    bornes = [x["debut_pct"] for x in virages] + [1.0]
    tours = [tr for tr in v.tours if tr.get("debut_s") is not None and tr.get("fin_s") is not None]
    cibles = [tr["n"] - 1 + b for tr in tours for b in bornes]
    ordre = sorted(range(len(cibles)), key=cibles.__getitem__)
    trouves = instants(course.t, v.distance, [cibles[i] for i in ordre])
    quand: list[float | None] = [None] * len(cibles)
    for i, x in zip(ordre, trouves):
        quand[i] = x
    vitesse = (course.longueur_m or 0) * 3.6
    out = {}
    nb = len(bornes)
    for j, tr in enumerate(tours):
        q = quand[j * nb:(j + 1) * nb]
        q[0], q[-1] = tr["debut_s"], tr["fin_s"]   # mêmes bornes de tour que course.json
        ps = []
        for k, x in enumerate(virages):
            a, b = q[k], q[k + 1]
            p = {"virage": x["id"], "tour": tr["n"], "debut_s": rounded(a), "fin_s": rounded(b),
                 "temps_s": rounded(b - a) if a is not None and b is not None and b > a else None,
                 "vitesse_min_kmh": None, "hors_piste": False, "stand": False}
            if p["temps_s"] is not None:
                k0, k1 = course.index_a(a), min(len(course.t) - 1, course.index_a(b) + 1)
                p["hors_piste"] = any(v.surface[i] == HORS_PISTE for i in range(k0, k1 + 1))
                p["stand"] = any(v.stand[i] or v.surface[i] in SURFACES_STAND for i in range(k0, k1 + 1))
                if vitesse:
                    vs = [(v.distance[i + 1] - v.distance[i]) / (course.t[i + 1] - course.t[i])
                          for i in range(k0, k1)
                          if v.distance[i] is not None and v.distance[i + 1] is not None
                          and course.t[i + 1] > course.t[i] and v.distance[i + 1] > v.distance[i]]
                    p["vitesse_min_kmh"] = rounded(min(vs) * vitesse, 1) if vs else None
            p["propre"] = (p["temps_s"] is not None and tr["n"] > 1 and not p["hors_piste"] and not p["stand"]
                           and not (v.car_idx == course.joueur and counted_between(course.incidents, a, b)))
            ps.append(p)
        out[tr["n"]] = ps
    drop_lost_control([p for ps in out.values() for p in ps], corner="virage", speed="vitesse_min_kmh", clean="propre")
    return out


def drop_lost_control(passes: list[dict], corner: str, speed: str, clean: str) -> None:
    """Retire des passages propres d'une voiture (en place) ceux où elle a perdu le contrôle sans quitter la
    piste (tête-à-queue, contact) : vitesse mini sous LOST_CONTROL_SHARE de sa vitesse mini médiane dans ce
    virage. Seule règle, partagée avec la télémétrie ; `corner`, `speed`, `clean` : les clés du format."""
    by_corner: dict[str, list[dict]] = {}
    for p in passes:
        if p[clean] and p.get(speed) is not None:
            by_corner.setdefault(p[corner], []).append(p)
    for ps in by_corner.values():
        usual = statistics.median(p[speed] for p in ps)
        for p in ps:
            if p[speed] < LOST_CONTROL_SHARE * usual:
                p[clean] = False


# ---------------------------------------------------------------- la piste change en pleine course

def periodes_comparees(course: Course, tous: dict[int, dict[int, list[dict]]]) -> list[dict] | None:
    """Quand la pluie arrive ou que la piste sèche (`iretro.track_state`), les périodes où la piste est dans l'état où j'ai le plus
    roulé : [{"debut_s", "fin_s"}]. Elles seules se comparent : les tours mouillés de l'un face aux tours secs de l'autre
    disaient que je perds 0,3 s par virage là où nous sommes à égalité. None : toute la course."""
    def milieu(p: dict) -> float:
        return (p["debut_s"] + p["fin_s"]) / 2

    track = TrackState((milieu(p), c, k, p["temps_s"]) for c, tours in tous.items() if c != course.joueur
                       for n, ps in tours.items() if n > 1 for k, p in enumerate(ps)
                       if p["temps_s"] is not None and not p["stand"])
    miens = [milieu(p) for ps in tous[course.joueur].values() for p in ps if p["propre"]]
    periodes = track.main_periods(miens, course.t[0], course.t[-1])
    return periodes and [{"debut_s": rounded(a), "fin_s": rounded(b)} for a, b in periodes]


def se_compare(periodes: list[dict] | None, debut_s: float | None, fin_s: float | None) -> bool:
    """Ce passage, ou ce tour, est-il tout entier dans une période comparée (`periodes_comparees`) ? Un tour commencé juste
    avant la pluie serait le meilleur des tours mouillés."""
    return periodes is None or (None not in (debut_s, fin_s)
                                and any(p["debut_s"] <= debut_s and fin_s <= p["fin_s"] for p in periodes))


def _compares(passages: dict[int, list[dict]], periodes: list[dict] | None) -> dict[int, list[dict]]:
    """Les passages d'une voiture, où ne restent propres que ceux des périodes comparées."""
    return {n: [{**p, "propre": p["propre"] and se_compare(periodes, p["debut_s"], p["fin_s"])} for p in ps]
            for n, ps in passages.items()}


def _stats(temps: list[float]) -> dict:
    return {
        "passages_propres": len(temps),
        "meilleur_s": rounded(min(temps)) if temps else None,
        "median_s": rounded(statistics.median(temps)) if temps else None,
        "moyen_s": rounded(statistics.fmean(temps)) if temps else None,
        "regularite_s": rounded(statistics.stdev(temps)) if len(temps) >= 2 else None,
    }


def stats_par_virage(passages: dict[int, list[dict]], virages: list[dict]) -> list[dict]:
    out = []
    for k, x in enumerate(virages):
        propres = [ps[k] for ps in passages.values() if ps[k]["propre"]]
        s = _stats([p["temps_s"] for p in propres])
        best = min(propres, key=lambda p: p["temps_s"], default=None)
        vmin = [p["vitesse_min_kmh"] for p in propres if p["vitesse_min_kmh"] is not None]
        out.append({"virage": x["id"], **s, "meilleur_tour_n": best["tour"] if best else None,
                    "vitesse_min_mediane_kmh": rounded(statistics.median(vmin), 1) if vmin else None,
                    "perte_moyenne_s": rounded(s["moyen_s"] - s["meilleur_s"]) if propres else None})
    return out


# ---------------------------------------------------------------- comparaison aux autres

def point_threshold(peloton_median_s: float | None) -> float:
    """Écart (à rythme égal) à partir duquel un virage est un point fort ou faible, et pas du bruit :
    seule règle, partagée par l'analyse d'une course et le bilan de la semaine."""
    return max(SEUIL_POINT_S, SEUIL_POINT_PCT / 100 * (peloton_median_s or 0))


def _seuil(e: dict) -> float:
    return point_threshold(e["peloton_median_s"])


def comparaison(mes_stats: list[dict], autres: dict[int, list[dict]], noms: dict[int, str | None],
                virages: list[dict]) -> dict:
    """Mon temps médian dans chaque virage face aux autres pilotes de ma classe.

    - ecart_s : mon médian moins le médian du peloton (médiane des médians des
      autres). Négatif : je suis plus rapide que le peloton dans ce virage.
    - ecart_a_rythme_egal_s : le même écart, une fois retiré ce qu'explique mon
      rythme général (le peloton ramené à mon rythme sur l'ensemble du tour).
      C'est lui qui fait ressortir le virage où « je prends la ramasse » alors
      que je suis dans le rythme ailleurs, et celui où je rattrape tout le monde.
    - rang : ma place dans ce virage parmi les pilotes comparés (1 = le plus rapide).
    """
    lignes = []
    for k, x in enumerate(virages):
        mien = mes_stats[k]["median_s"]
        leurs = {c: s[k]["median_s"] for c, s in autres.items()
                 if s[k]["median_s"] is not None and s[k]["passages_propres"] >= PASSAGES_MIN}
        meilleurs = {c: s[k]["meilleur_s"] for c, s in autres.items() if s[k]["meilleur_s"] is not None}
        lignes.append({"virage": x["id"], "mon_median_s": mien, "leurs": leurs, "meilleurs": meilleurs})
    # rythme : sur les virages où tout le monde est comparable
    comparables = [ln for ln in lignes if ln["mon_median_s"] is not None and ln["leurs"]]
    peloton = {id(ln): statistics.median(ln["leurs"].values()) for ln in comparables}
    # rythme général : médiane des rapports virage par virage, pour qu'un seul
    # virage raté ne fasse pas paraître tous les autres meilleurs
    # (un seul virage comparable : son rapport serait mon rythme, et son écart toujours nul)
    rythme = statistics.median(ln["mon_median_s"] / peloton[id(ln)] for ln in comparables) if len(comparables) > 1 else None
    out = []
    for ln in lignes:
        mien, leurs = ln["mon_median_s"], ln["leurs"]
        best_c = min(ln["meilleurs"], key=ln["meilleurs"].get, default=None)
        e = {"virage": ln["virage"], "pilotes_compares": len(leurs), "mon_median_s": mien,
             "peloton_median_s": None, "ecart_s": None, "ecart_pct": None, "ecart_a_rythme_egal_s": None,
             "rang": None, "meilleur_classe_s": ln["meilleurs"].get(best_c), "meilleur_classe_pilote": noms.get(best_c),
             "plus_rapide_que": None}
        if mien is not None and leurs:
            pm = peloton[id(ln)]
            e.update({
                "peloton_median_s": rounded(pm), "ecart_s": rounded(mien - pm), "ecart_pct": rounded(100 * (mien - pm) / pm, 2),
                "ecart_a_rythme_egal_s": rounded(mien - pm * rythme) if rythme else None,
                "rang": 1 + sum(1 for x in leurs.values() if x < mien),
                "plus_rapide_que": rounded(100 * sum(1 for x in leurs.values() if x > mien) / len(leurs), 1),
            })
        out.append(e)
    tri = sorted((e for e in out if e["ecart_a_rythme_egal_s"] is not None), key=lambda e: e["ecart_a_rythme_egal_s"])
    return {
        "reference": "pilotes de ma classe, temps médian sur leurs passages propres",
        "rythme_relatif": rounded(rythme, 4),
        "virages": out,
        # mes 3 virages les plus forts et les plus faibles, à rythme égal
        "points_forts": [e["virage"] for e in tri[:3] if e["ecart_a_rythme_egal_s"] <= -_seuil(e)],
        "points_faibles": [e["virage"] for e in reversed(tri[-3:]) if e["ecart_a_rythme_egal_s"] >= _seuil(e)],
    }


# ---------------------------------------------------------------- enchaînements de virages

def sequences(nb_virages: int) -> list[tuple[int, ...]]:
    """Suites de virages consécutifs (indices) de LONGUEURS_ENCHAINEMENT virages.
    Le dernier virage s'enchaîne avec le premier du tour suivant."""
    return [tuple((i + j) % nb_virages for j in range(n))
            for n in LONGUEURS_ENCHAINEMENT if n < nb_virages for i in range(nb_virages)]


def enchainements_voiture(passages: dict[int, list[dict]], seqs: list[tuple[int, ...]]) -> list[list[dict]]:
    """Pour chaque suite, chaque fois que la voiture l'a enchaînée proprement :
    [{"tour", "temps_s", "debut_s", "fin_s"}]. Le temps est celui d'un seul
    passage continu, pas la somme de meilleurs passages pris dans des tours différents."""
    out = []
    for seq in seqs:
        faits = []
        for n in sorted(passages):
            ps, suite = [], n
            for j, k in enumerate(seq):
                if j and k < seq[j - 1]:
                    suite += 1                       # on passe la ligne : virage du tour suivant
                tour = passages.get(suite)
                if not tour or not tour[k]["propre"]:
                    break
                ps.append(tour[k])
            else:
                faits.append({"tour": n, "temps_s": rounded(sum(p["temps_s"] for p in ps)),
                              "debut_s": ps[0]["debut_s"], "fin_s": ps[-1]["fin_s"]})
        out.append(faits)
    return out


def enchainements(tous: dict[int, dict[int, list[dict]]], moi: int, autres: list[int], virages: list[dict],
                  mes_stats: list[dict], rythme: float | None, sources: list[dict]) -> dict:
    """Mes enchaînements de virages, et le meilleur.

    Pour chaque suite de virages consécutifs : mon meilleur passage continu,
    ce qu'il perd face à la somme de mes meilleurs passages dans ces virages
    (`perte_enchainement_s` : ce que coûte de les enchaîner), et l'écart aux
    pilotes de ma classe, à rythme égal comme pour les virages. Le meilleur
    enchaînement est celui où je suis le plus fort face aux autres, en % du
    temps (pour comparer des suites de longueurs différentes) ; sans autres
    pilotes comparables, celui que j'enchaîne le mieux."""
    seqs = sequences(len(virages))
    miens = enchainements_voiture(tous[moi], seqs)
    leurs = {c: enchainements_voiture(tous[c], seqs) for c in autres}
    liste = []
    for i, seq in enumerate(seqs):
        temps = [f["temps_s"] for f in miens[i]]
        best = min(miens[i], key=lambda f: f["temps_s"], default=None)
        somme = [mes_stats[k]["meilleur_s"] for k in seq]
        somme = rounded(sum(somme)) if None not in somme else None
        meds = [statistics.median(f["temps_s"] for f in l[i]) for l in leurs.values() if len(l[i]) >= PASSAGES_MIN]
        mien = statistics.median(temps) if temps else None
        e = {"id": f"{virages[seq[0]]['id']}-{virages[seq[-1]]['id']}", "virages": [virages[k]["id"] for k in seq],
             "passages_propres": len(temps), "meilleur_s": best["temps_s"] if best else None,
             "meilleur_tour_n": best["tour"] if best else None, "median_s": rounded(mien),
             "somme_meilleurs_s": somme,
             "perte_enchainement_s": rounded(best["temps_s"] - somme) if best and somme is not None else None,
             "pilotes_compares": len(meds), "peloton_median_s": None, "ecart_s": None,
             "ecart_a_rythme_egal_s": None, "ecart_a_rythme_egal_pct": None, "rang": None,
             "meilleur_passage": None}
        if best:
            e["meilleur_passage"] = {**best, "videos": videos_covering(sources, best["debut_s"], best["fin_s"])
                                     if best["debut_s"] is not None and best["fin_s"] is not None else []}
        if mien is not None and meds:
            pm = statistics.median(meds)
            e.update({"peloton_median_s": rounded(pm), "ecart_s": rounded(mien - pm), "rang": 1 + sum(1 for x in meds if x < mien)})
            if rythme:
                e["ecart_a_rythme_egal_s"] = rounded(mien - pm * rythme)
                e["ecart_a_rythme_egal_pct"] = rounded(100 * (mien - pm * rythme) / pm, 2)
        liste.append(e)
    compares = [e for e in liste if e["ecart_a_rythme_egal_pct"] is not None]
    if compares:
        meilleur = min(compares, key=lambda e: e["ecart_a_rythme_egal_pct"])
        pire = max(compares, key=lambda e: e["ecart_a_rythme_egal_pct"])
        critere = "écart aux pilotes de ma classe à rythme égal, en %"
    else:
        perso = [e for e in liste if e["perte_enchainement_s"] is not None and e["somme_meilleurs_s"]]
        meilleur = min(perso, key=lambda e: e["perte_enchainement_s"] / e["somme_meilleurs_s"], default=None)
        pire = max(perso, key=lambda e: e["perte_enchainement_s"] / e["somme_meilleurs_s"], default=None)
        critere = "perte d'enchaînement face à mes meilleurs passages, en %"
    return {"longueurs": list(LONGUEURS_ENCHAINEMENT), "critere": critere,
            "meilleur": meilleur["id"] if meilleur else None,
            "a_travailler": pire["id"] if pire and pire is not meilleur else None, "liste": liste}


# ---------------------------------------------------------------- document complet

def analyser(course: Course, virages: list[dict], info_decoupage: dict) -> dict:
    moi = course.moi
    tous = {c: passages_voiture(course, v, virages) for c, v in course.voitures.items()}
    periodes = periodes_comparees(course, tous)
    compares = {c: _compares(p, periodes) for c, p in tous.items()}
    stats = {c: stats_par_virage(p, virages) for c, p in compares.items()}
    mes_passages, mes_stats = tous[moi.car_idx], stats[moi.car_idx]
    autres = {c: s for c, s in stats.items() if c != moi.car_idx and course.voitures[c].classe_id == moi.classe_id}
    noms = {c: v.nom for c, v in course.voitures.items()}

    # tours : temps par virage et perte face à mon meilleur passage
    tours = []
    for tr in moi.tours:
        ps = mes_passages.get(tr["n"])
        if not ps:
            continue
        tours.append({
            "n": tr["n"], "temps_s": tr.get("temps_officiel_s") or tr.get("temps_s"), "propre": bool(tr.get("propre")),
            "virages_s": [p["temps_s"] for p in ps],
            "perte_s": [rounded(p["temps_s"] - s["meilleur_s"]) if None not in (p["temps_s"], s["meilleur_s"])
                        and se_compare(periodes, p["debut_s"], p["fin_s"]) else None for p, s in zip(ps, mes_stats)],
        })
    propres = [t["temps_s"] for t in tours if t["propre"] and t["temps_s"]]
    meilleur_tour = min(propres, default=None)
    theo = moi.tour_theorique_s

    sources = video_sources(course.manifeste)
    passages = []
    for n in sorted(mes_passages):
        for p in mes_passages[n]:
            videos = (videos_covering(sources, p["debut_s"], p["fin_s"])
                      if p["debut_s"] is not None and p["fin_s"] is not None else [])
            passages.append({"id": f"{p['virage']}-T{n}", **p, "videos": videos})

    carte = course.circuit
    sortie_virages = []
    for x in virages:
        xy = position_on_map(carte, x["apex_pct"]) if carte and x.get("apex_pct") is not None else None
        sortie_virages.append({**x, "carte": {"x": round(xy[0], 1), "y": round(xy[1], 1)} if xy else None})

    voitures = []
    for c, v in course.voitures.items():
        s = stats[c]
        tp = [tr.get("temps_officiel_s") or tr.get("temps_s") for tr in v.tours if tr.get("propre")]
        voitures.append({
            "car_idx": c, "nom": v.nom, "classe_id": v.classe_id, "moi": c == moi.car_idx,
            "meilleur_tour_s": rounded(min(tp)) if tp else None,
            "regularite_s": rounded(statistics.stdev(tp)) if len(tp) >= 2 else None,
            "virages": [{k: e[k] for k in ("virage", "passages_propres", "meilleur_s", "median_s", "regularite_s")}
                        for e in s],
            "tours": {str(n): [p["temps_s"] for p in ps] for n, ps in sorted(tous[c].items())},
        })

    reg_virages = [s["regularite_s"] for s in mes_stats if s["regularite_s"] is not None]
    cmp_ = comparaison(mes_stats, autres, noms, virages)
    return {
        "format": FORMAT, "version": VERSION, "course": course.id,
        "iracing": course.manifeste.get("iracing"),   # version du simulateur qui a produit les données
        "calcul": {"le": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "outil": code_version(),
                   "course_version": course.manifeste.get("version"), "carte": bool(carte)},
        "decoupage": {**info_decoupage, "nb_virages": len(virages), "longueur_m": course.longueur_m,
                      "virages": sortie_virages},
        "pilote": {"car_idx": moi.car_idx, "nom": moi.nom},
        "periodes_comparees": periodes,
        "resume": {
            "tours_propres": len(propres),
            "meilleur_tour_s": rounded(meilleur_tour),
            "tour_moyen_s": rounded(statistics.fmean(propres)) if propres else None,
            "tour_theorique_s": theo,
            "gain_theorique_s": rounded(max(0.0, meilleur_tour - theo)) if meilleur_tour and theo else None,
            "regularite_tours_s": rounded(statistics.stdev(propres)) if len(propres) >= 2 else None,
            "regularite_virages_s": rounded(statistics.fmean(reg_virages)) if reg_virages else None,
            "perte_moyenne_par_tour_s": rounded(sum(s["perte_moyenne_s"] for s in mes_stats if s["perte_moyenne_s"] is not None)),
        },
        "virages": mes_stats,
        "tours": tours,
        "comparaison": cmp_,
        "enchainements": enchainements(compares, moi.car_idx, list(autres), virages, mes_stats,
                                       cmp_["rythme_relatif"], sources),
        "passages": passages,
        "voitures": voitures,
    }
