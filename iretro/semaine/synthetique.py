"""Semaine synthétique pour le bilan de la semaine, sans iRacing.

Trois courses de la course synthétique de l'analyse de performance
(iretro/perf/synthetique.py : circuit de 4 km à 7 virages, 8 voitures), sur la
même semaine, où je progresse d'une course à l'autre (rythme 1,000 → 0,995 →
0,990) en gardant mon point faible au V3 et mon point fort au V5. Chaque
course a ses moments : départ, une bataille, un dépassement réussi au V5, un
dépassement subi au V3 (2e course), et l'arrivée. La deuxième course est la
plus propre (0 incident). Les mêmes moments sont écrits comme événements (`events.json`, d'où le
bilan tire dépassements et fautes) et comme moments du montage (`course.json`).

  python -m iretro.semaine.synthetique [RACINE]
      défaut : iRacingRetro/demo ; puis python -m iretro.semaine --racine RACINE --tout
"""
from __future__ import annotations

import statistics
import sys
from dataclasses import replace
from pathlib import Path

from ..formats import EVENTS
from ..perf import synthetique as ps

SAISON, SEMAINE = 7777, 4
RYTHMES = [1.0, 0.995, 0.99]
INCIDENTS = [4, 0, 2]
DATES = ["2026-12-14T20:00:00", "2026-12-16T21:00:00", "2026-12-18T20:30:00"]
CLE = f"{SAISON}-{SEMAINE}_9999-1"


def _moment(mid, type_, label, a, b, pic, lap, score, adv=None, avant=None, apres=None, desc="", tags=()):
    return {"id": mid, "type": type_, "label": label, "start_s": round(a, 3), "end_s": round(b, 3),
            "peak_s": round(pic, 3), "lap": lap, "score": score, "opponent": adv,
            "position_before": avant, "position_after": apres, "slow_motion": [], "tags": list(tags),
            "details": {}, "description": desc, "retenu": score >= 25, "clip": None}


# Type et étiquettes d'events.json d'un moment synthétique (noms de course.json).
KINDS = {"depart": "start", "bataille": "battle", "depassement_gagne": "overtake", "depassement_perdu": "overtaken",
         "arrivee": "close_finish", "incident_evite": "avoidance", "sortie_piste": "off_track", "erreur": "mistake",
         "incident": "incident"}
TAGS = {"dernier_tour": "last_lap", "erreur_adverse": "opponent_in_trouble", "pendant_mon_incident": "during_my_incident",
        "perte_de_controle": "lost_control"}


def evenement(mo: dict, **champs) -> dict:
    """L'événement d'events.json d'un moment synthétique (`m03` → `e03`) ; `champs` le précise
    (`caused_by`, `counted`, `my_reaction`…)."""
    kind = KINDS[mo["type"]]
    return {"id": f"e{mo['id'][1:]}", "kind": kind, "start_s": mo["start_s"], "end_s": mo["end_s"],
            "peak_s": mo["peak_s"], "lap": mo["lap"], "score": mo["score"], "opponent": mo["opponent"],
            "position_before": mo["position_before"], "position_after": mo["position_after"],
            "tags": [TAGS[t] for t in mo["tags"] if t in TAGS], "details": {}, "key_windows": [],
            "my_reaction": None, "cost_s": None, "caused_by": None, "sources": ["replay"], "corner": None,
            "confidence": "measured", "children": [], "counted": True if kind in ("overtake", "overtaken") else None,
            **champs}


def cote_a_cote(mo: dict) -> dict:
    """Le côte à côte qui mène à un dépassement synthétique : 3 s dans le dernier tour, 1 s ailleurs."""
    duree = 3.0 if "dernier_tour" in mo["tags"] else 1.0
    return {**evenement(mo, id=f"s{mo['id'][1:]}", kind="side_by_side", counted=None, tags=[]),
            "start_s": round(mo["peak_s"] - duree, 3), "end_s": mo["peak_s"]}


def evenements(moments: list[dict]) -> dict:
    """Le document events.json des moments synthétiques d'une course."""
    return {"sources": ["replay"], "settings": {}, "player": {"car_idx": ps.JOUEUR, "name": "Moi", "car_number": "1"},
            "race": {"start_s": ps.DEPART_S, "checkered_s": None, "finish_s": None, "laps": ps.TOURS, "ref_lap_s": None},
            "events": [evenement(mo) for mo in moments]
            + [cote_a_cote(mo) for mo in moments if mo["type"] == "depassement_gagne"], "pit_stops": [], "laps": None}


def course(k: int) -> ps.Synthese:
    """La k-ième course de la semaine (0, 1, 2)."""
    pilotes = list(ps.PILOTES)
    pilotes[ps.JOUEUR] = replace(pilotes[ps.JOUEUR], rythme=RYTHMES[k])
    s = ps.generer(graine=7 + k, pilotes=pilotes)
    m = s.manifeste
    cid = f"semaine_synth_{k + 1}"
    m["id"] = cid
    m["date"] = DATES[k]
    m["serie"] = {"id": 1, "saison_id": SAISON, "semaine": SEMAINE, "categorie": "Road"}
    m["cles"] = {"week_end": f"{SAISON}-{SEMAINE}", "combo": "9999-1"}
    m["plateau"] = {"partants": len(pilotes), "sof_estime": 1500, "split": None, "nb_splits": None}
    m["conditions"] = {"air_c": 18 + k, "piste_c": 33.0, "piste_moyenne_c": 25 + 2 * k}
    for c in m["clips"]:
        c["fichier"] = c["fichier"].replace("perf_synthetique", cid)
    ce = m["videos"]["course_entiere"]
    for seg in [ce] + ce["segments"]:
        seg["fichier"] = seg["fichier"].replace("perf_synthetique", cid)
    meilleurs = []
    for v in m["voitures"]:
        tp = [t["temps_s"] for t in v["tours"] if t["propre"]]
        v["incidents"] = INCIDENTS[k] if v["car_idx"] == ps.JOUEUR else 0
        v["resume"] = {"tours": len(v["tours"]), "tours_propres": len(tp), "meilleur_tour_s": min(tp),
                       "meilleur_tour_n": next(t["n"] for t in v["tours"] if t["propre"] and t["temps_s"] == min(tp)),
                       "tour_moyen_s": round(statistics.fmean(tp), 3)}
        meilleurs.append(v["resume"])
    moi = m["voitures"][ps.JOUEUR]
    best_c = min(r["meilleur_tour_s"] for r in meilleurs)
    best_moy = min(r["tour_moyen_s"] for r in meilleurs)
    tp = [t["temps_s"] for t in moi["tours"] if t["propre"]]
    r = moi["resume"]
    m["resultat"] = {
        "grille": 5, "arrivee": 4 if k else 5, "places_gagnees": 1 if k else 0, "tours": ps.TOURS,
        "incidents": INCIDENTS[k], "meilleur_tour_s": r["meilleur_tour_s"], "tour_moyen_s": r["tour_moyen_s"],
        "regularite_s": round(statistics.stdev(tp), 3), "tour_theorique_s": None,
        "meilleur_tour_course_s": best_c, "ecart_meilleur_tour_s": round(r["meilleur_tour_s"] - best_c, 3),
        "ecart_meilleur_tour_pct": round(100 * (r["meilleur_tour_s"] - best_c) / best_c, 2),
        "meilleur_tour_moyen_course_s": best_moy, "ecart_tour_moyen_s": round(r["tour_moyen_s"] - best_moy, 3),
        "ecart_tour_moyen_pct": round(100 * (r["tour_moyen_s"] - best_moy) / best_moy, 2)}
    j = ps.JOUEUR
    t = lambda d: s.instant(j, d)                                    # noqa: E731
    v5, v3 = ps.VIRAGES[4][0], ps.VIRAGES[2][0]
    emma = {"car_idx": 4, "name": "Emma Durand", "car_number": "14"}
    carla = {"car_idx": 2, "name": "Carla Rossi", "car_number": "12"}
    moments = [
        _moment("m01", "depart", "Départ", ps.DEPART_S - 5, t(0.9), ps.DEPART_S, 1, 90, desc="Départ depuis la P5."),
        _moment("m02", "bataille", "Bataille", t(1.5), t(2 + v5 + 0.02), t(2 + v5), 3, 70 + 5 * k, emma, 5, 4,
                f"Attaque sur Emma Durand, tour 3, pendant {t(2 + v5 + 0.02) - t(1.5):.0f} s.", ["attaque"]),
        _moment("m03", "depassement_gagne", "Dépassement", t(2 + v5 - 0.05), t(2 + v5 + 0.05), t(2 + v5), 3, 80, emma,
                5, 4, "Je dépasse Emma Durand, tour 3 : P5 → P4."),
        _moment("m05", "arrivee", "Arrivée", t(ps.TOURS - 0.1), t(ps.TOURS) + 3, t(ps.TOURS), ps.TOURS, 85,
                desc="Arrivée à 0,6 s de Carla Rossi."),
    ]
    if k == 1:
        moments.insert(3, _moment("m04", "depassement_perdu", "Dépassement subi", t(5 + v3 - 0.05), t(5 + v3 + 0.05),
                                  t(5 + v3), 6, 70, carla, 4, 5, "Carla Rossi me dépasse, tour 6 : P4 → P5."))
        moments.append(_moment("m06", "depassement_gagne", "Dépassement", t(6 + v5 - 0.05), t(6 + v5 + 0.05),
                               t(6 + v5), 7, 95, carla, 5, 4, "Je redépasse Carla Rossi, dernier tour : P5 → P4.",
                               ["dernier_tour"]))
    m["moments"] = moments
    return s


def ecrire(racine: Path, analyser: bool = True) -> list[Path]:
    """Écrit les trois courses dans racine/courses/ et, par défaut, leur analyse de performance."""
    from .. import perf
    dossiers = []
    for k in range(len(RYTHMES)):
        d = Path(racine) / "courses" / f"semaine_synth_{k + 1}"
        s = course(k)
        ps.ecrire(d, s)
        EVENTS.write(d, evenements(s.manifeste["moments"]))
        if analyser:
            perf.analyser_dossier(d, racine)
        dossiers.append(d)
    return dossiers


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        racine = Path(argv[0])
    else:
        from ..common import DATA_DIR
        racine = Path(DATA_DIR) / "demo"
    ecrire(racine)
    print(f"Semaine synthétique écrite dans {racine / 'courses'}\n"
          f"Puis : python -m iretro.semaine --racine \"{racine}\" {CLE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
