"""Mon évolution, course après course."""
from __future__ import annotations

from .. import weather
from ..values import rounded
from .donnees import CourseSemaine
from .valeurs import ma_voiture
from .videos import video_tour


def evolution(courses: list[CourseSemaine]) -> dict:
    """Chaque course de la semaine, dans l'ordre, avec le contexte qui explique ses chiffres."""
    lignes = []
    for c in courses:
        best_n = (ma_voiture(c.manifeste).get("resume") or {}).get("meilleur_tour_n")
        m, a = c.manifeste, (c.analyse or {}).get("resume") or {}
        r, meteo, plateau = m.get("resultat") or {}, weather.of_course(m) or {}, m.get("plateau") or {}
        moi = ma_voiture(m)
        autres = [v.get("incidents") for v in m.get("voitures") or [] if v is not moi]
        reg, moy = r.get("regularite_s"), r.get("tour_moyen_s")
        lignes.append({
            "course": c.id, "date": c.date, "grille": r.get("grille"), "arrivee": r.get("arrivee"),
            "tours_propres": (moi.get("resume") or {}).get("tours_propres"),
            "meilleur_tour_s": r.get("meilleur_tour_s"), "tour_moyen_s": moy, "regularite_s": reg,
            "best_lap_n": best_n, "best_lap_videos": video_tour(c, best_n) if best_n is not None else [],
            "regularite_pct": rounded(100 * reg / moy, 2) if reg is not None and moy else None,
            "tour_theorique_s": a.get("tour_theorique_s") or r.get("tour_theorique_s"),
            "gain_theorique_s": a.get("gain_theorique_s"),
            "ecart_meilleur_tour_s": r.get("ecart_meilleur_tour_s"), "ecart_meilleur_tour_pct": r.get("ecart_meilleur_tour_pct"),
            "ecart_tour_moyen_s": r.get("ecart_tour_moyen_s"), "ecart_tour_moyen_pct": r.get("ecart_tour_moyen_pct"),
            "contexte": {
                "meilleur_tour_course_s": r.get("meilleur_tour_course_s"), "partants": plateau.get("partants"),
                "sof_estime": plateau.get("sof_estime"),
                "piste_c": meteo.get("track_c"), "air_c": meteo.get("air_c"),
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
