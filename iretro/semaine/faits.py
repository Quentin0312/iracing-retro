"""Les faits marquants de la semaine, en phrases."""
from __future__ import annotations

from ..values import rounded
from .donnees import CourseSemaine, one_per_race
from .valeurs import ma_voiture
from .videos import video_tour


def _fr(x, nd=1) -> str:
    """Nombre à la française : 0,4."""
    return f"{x:.{nd}f}".replace(".", ",")


def _chrono(s: float | None) -> str:
    if s is None:
        return "?"
    m, sec = divmod(s, 60)
    return f"{int(m)}:{sec:06.3f}".replace(".", ",") if m else f"{_fr(sec, 3)} s"


def _volume(courses: list[CourseSemaine], nb: int, longueur_m: float | None) -> dict:
    """Courses (`nb`), tours, kilomètres et temps en piste."""
    tours = 0
    temps = 0.0
    for c in courses:
        moi = ma_voiture(c.manifeste)
        trs = [t for t in moi.get("tours") or [] if t.get("temps_s")]
        tours += len(trs)
        temps += sum(t["temps_s"] for t in trs)
    km = tours * longueur_m / 1000 if longueur_m else None
    texte = f"{tours} tours" + (f", {round(km)} km" if km else "") + \
            f" en {nb} course{'s' if nb > 1 else ''}"
    return {"id": "volume", "titre": "La semaine en chiffres", "texte": texte,
            "valeurs": {"courses": nb, "tours": tours, "km": rounded(km, 1), "temps_en_piste_s": rounded(temps, 1)}}


def _meilleur_tour(courses: list[CourseSemaine]) -> dict | None:
    """Mon meilleur tour propre de la semaine."""
    best = None
    for c in courses:
        moi = ma_voiture(c.manifeste)
        for t in moi.get("tours") or []:
            v = t.get("temps_officiel_s") or t.get("temps_s")
            if t.get("propre") and v and (best is None or v < best[0]):
                best = (v, c, t["n"])
    if not best:
        return None
    v, c, n = best
    r = c.manifeste.get("resultat") or {}
    ctx = f", à {_fr(r['ecart_meilleur_tour_pct'], 2)} % du meilleur de la course" \
        if r.get("ecart_meilleur_tour_pct") is not None and r.get("meilleur_tour_s") == v else ""
    return {"id": "meilleur_tour", "titre": "Meilleur tour de la semaine",
            "texte": f"{_chrono(v)} au tour {n} ({c.date[:10]}){ctx}.",
            "valeurs": {"temps_s": v, "course": c.id, "tour": n},
            "contexte": {"meilleur_tour_course_s": r.get("meilleur_tour_course_s"),
                         "partants": (c.manifeste.get("plateau") or {}).get("partants")},
            "videos": video_tour(c, n)}


def _progression(courses: list[CourseSemaine], evo: dict) -> dict | None:
    """Mon meilleur tour depuis la première course de la semaine."""
    t = evo.get("tendance")
    if not t or len(courses) < 2 or t.get("gain_s") is None:
        return None
    texte = (f"Tu as gagné {_fr(t['gain_s'], 2)} s sur ton meilleur tour depuis ta première course de la semaine."
             if t["gain_s"] > 0 else "Ton meilleur tour de la semaine date de ta première course.")
    return {"id": "progression", "titre": "Progression", "texte": texte, "valeurs": t}


def _course_la_plus_propre(courses: list[CourseSemaine]) -> dict | None:
    """La course avec le moins d'incidents (contexte), puis de sorties de piste."""
    if len(courses) < 2:
        return None

    def salete(c):
        moi = ma_voiture(c.manifeste)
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
    return {"id": "course_la_plus_propre", "titre": "Ta course la plus propre",
            "texte": f"{propre.date[:10]} : " + ", ".join(bouts) + ".",
            "valeurs": {"course": propre.id, "incidents": inc, "tours_hors_piste": hors}}


def _pire_virage(carte: list[dict]) -> dict | None:
    """Le virage qui me coûte le plus par tour."""
    notes = [e for e in carte if e["perte_par_tour_s"] is not None]
    if not notes:
        return None
    pire = max(notes, key=lambda e: e["perte_par_tour_s"])
    detail = f" dont {_fr(pire['ecart_a_rythme_egal_s'], 2)} s face aux pilotes de ton rythme" \
        if (pire["ecart_a_rythme_egal_s"] or 0) > 0 else ""
    return {"id": "pire_virage", "titre": "Ton pire virage",
            "texte": f"{pire['nom'] or pire['id']} : {_fr(pire['perte_par_tour_s'], 2)} s perdues par tour{detail}.",
            "valeurs": {"virage": pire["id"], "perte_par_tour_s": pire["perte_par_tour_s"],
                        "perte_moyenne_s": pire["perte_moyenne_s"],
                        "ecart_a_rythme_egal_s": pire["ecart_a_rythme_egal_s"]},
            "contexte": {"passages_propres": pire["passages_propres"]}}


def _meilleur_virage(carte: list[dict], comparaison: dict) -> dict | None:
    """Le virage où je reprends le plus aux pilotes de mon rythme."""
    if not comparaison["points_forts"]:
        return None
    vid = comparaison["points_forts"][0]
    e = next(x for x in comparaison["virages"] if x["virage"] == vid)
    nom = next((v["nom"] for v in carte if v["id"] == vid), None) or vid
    return {"id": "meilleur_virage", "titre": "Ton meilleur virage",
            "texte": f"{nom} : tu reprends {_fr(-e['ecart_a_rythme_egal_s'], 2)} s par tour aux pilotes de ton rythme.",
            "valeurs": {"virage": vid, "ecart_a_rythme_egal_s": e["ecart_a_rythme_egal_s"],
                        "plus_rapide_que": e["plus_rapide_que"]},
            "contexte": {"courses": e["courses"]}}


def _meilleur_enchainement(ench: dict | None, noms: dict[str, str]) -> dict | None:
    """La suite de virages où je suis le plus fort."""
    if not ench or not ench["meilleur"]:
        return None
    e = next(x for x in ench["liste"] if x["id"] == ench["meilleur"])
    suite = " → ".join(noms.get(v, v) for v in e["virages"])
    if e["ecart_a_rythme_egal_s"] is not None and e["ecart_a_rythme_egal_s"] < 0:
        texte = f"{suite} : tu y reprends {_fr(-e['ecart_a_rythme_egal_s'], 2)} s par tour aux pilotes de ton rythme."
    else:
        texte = f"{suite} : ton meilleur passage continu, {_chrono(e['meilleur_s'])}, " \
                f"n'est qu'à {_fr(e['perte_enchainement_s'] or 0, 2)} s de tes meilleurs passages mis bout à bout."
    return {"id": "meilleur_enchainement", "titre": "Ton meilleur enchaînement", "texte": texte,
            "valeurs": {k: e[k] for k in ("id", "virages", "meilleur_s", "somme_meilleurs_s",
                                           "perte_enchainement_s", "ecart_a_rythme_egal_s",
                                           "ecart_a_rythme_egal_pct", "meilleur_course", "meilleur_tour_n")},
            "contexte": {"courses": e["courses"], "critere": ench["critere"]},
            "videos": (e.get("meilleur_passage") or {}).get("videos") or []}


def _virage_en_progres(prog: dict | None, noms: dict[str, str]) -> dict | None:
    """Le virage où j'ai le plus progressé entre la première et la dernière course."""
    if not prog or len(prog["courses"]) < 2 or not prog.get("plus_grand_progres"):
        return None
    v = next(x for x in prog["virages"] if x["virage"] == prog["plus_grand_progres"])
    return {"id": "virage_en_progres", "titre": "Le virage où tu as le plus progressé",
            "texte": f"{noms.get(v['virage'], v['virage'])} : {_fr(v['gain_s'], 2)} s gagnées sur ton passage "
                     "médian entre ta première et ta dernière course.",
            "valeurs": {"virage": v["virage"], "gain_s": v["gain_s"],
                        "tendance_s_par_course": v["tendance_s_par_course"]},
            "contexte": {"courses": len(prog["courses"])}}


def _en_piste(courses: list[CourseSemaine], depassements: dict) -> dict | None:
    """Dépassements et places gagnées."""
    places = [(c.manifeste.get("resultat") or {}).get("places_gagnees") for c in courses]
    places = [p for p in places if p is not None]
    if not places and not depassements["liste"]:
        return None
    return {"id": "places", "titre": "En piste",
            "texte": f"{depassements['gagnes']} dépassement{'s' if depassements['gagnes'] > 1 else ''} réussi"
                     f"{'s' if depassements['gagnes'] > 1 else ''}, {depassements['perdus']} subi"
                     f"{'s' if depassements['perdus'] > 1 else ''}"
                     + (f", {sum(places):+d} place{'s' if abs(sum(places)) > 1 else ''} de la grille à l'arrivée"
                        if places else "") + ".",
            "valeurs": {"depassements_gagnes": depassements["gagnes"], "depassements_perdus": depassements["perdus"],
                        "places_gagnees": sum(places) if places else None}}


def _texte_action(m: dict) -> str:
    face = f" face à {m['adversaire']}" if m["adversaire"] else ""
    quoi = {"overtake": "Dépassement", "battle": "Bataille", "start": "Départ", "finish": "Arrivée serrée",
            "avoidance": "Incident évité"}[m["type"]]
    return f"{quoi}{face}, tour {m['tour']}." if m["tour"] else f"{quoi}{face}."


def _action_marquante(action: dict | None) -> dict | None:
    """L'action de la semaine."""
    if not action:
        return None
    return {"id": "action_de_la_semaine", "titre": "L'action de la semaine",
            "texte": _texte_action(action),
            "valeurs": {"moment": action["id"], "type": action["type"], "course": action["course"],
                        "places_won": action["places_won"], "side_by_side_s": action["side_by_side_s"]},
            "videos": [action["video"]] if action["video"] else []}


def faits(courses: list[CourseSemaine], carte: list[dict], comparaison: dict, evo: dict,
          depassements: dict, action: dict | None, longueur_m: float | None,
          ench: dict | None = None, prog: dict | None = None) -> list[dict]:
    """Les faits marquants de la semaine : une phrase, les valeurs dont elle est tirée, et de quoi la revoir."""
    noms = {v["id"]: v["nom"] or v["id"] for v in carte}
    races = one_per_race(courses)
    trouves = [
        _volume(courses, len(races), longueur_m), _meilleur_tour(courses), _progression(races, evo), _course_la_plus_propre(races),
        _pire_virage(carte), _meilleur_virage(carte, comparaison), _meilleur_enchainement(ench, noms),
        _virage_en_progres(prog, noms), _en_piste(races, depassements), _action_marquante(action),
    ]
    return [fait for fait in trouves if fait]
