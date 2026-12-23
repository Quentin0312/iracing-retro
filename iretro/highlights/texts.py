"""La phrase qui décrit un moment, et le résumé d'une détection."""
from __future__ import annotations

from ..trace import Trace
from .moment import Moment
from .names import LABELS


def _number(value: float, decimals: int = 1) -> str:
    """Un nombre à la française : virgule."""
    return f"{value:.{decimals}f}".replace(".", ",")


def describe(trace: Trace, m: Moment) -> str:
    opp = f"{trace.name(m.opponent)} (n°{trace.number(m.opponent)})" if m.opponent is not None and trace.number(m.opponent) \
        else (trace.name(m.opponent) if m.opponent is not None else "")
    tour = f"tour {m.lap}" if m.lap else ""
    d = m.details
    if m.type == "depart":
        g = d.get("places_premier_tour")
        txt = f"Départ depuis la P{m.position_before}"
        if g is not None:
            txt += f", P{m.position_after} à la fin du premier tour" + (f" ({g:+d})" if g else "")
        return txt + "."
    if m.type == "depassement_gagne":
        txt = f"Je dépasse {opp}, {tour} : P{m.position_before} → P{m.position_after}."
        return txt + (" Il venait de faire une erreur." if "erreur_adverse" in m.tags else "")
    if m.type == "depassement_perdu":
        txt = f"{opp} me dépasse, {tour} : P{m.position_before} → P{m.position_after}."
        return txt + (" Pendant mon incident." if "pendant_mon_incident" in m.tags else "")
    if m.type == "bataille":
        what = {"defense": "Défense face à", "attaque": "Attaque sur"}.get(d.get("role"), "Bataille avec")
        n = d["changements_de_position"]
        swaps = f", {n} changement{'s' if n > 1 else ''} de position" if n else ""
        return f"{what} {opp}, {tour}, pendant {d['duree_s']:.0f} s (écart minimum {_number(d['ecart_min_s'], 2)} s{swaps})."
    if m.type in ("incident", "sortie_piste", "erreur"):
        base = {"incident": "Incident", "sortie_piste": "Sortie de piste", "erreur": "Erreur de pilotage"}[m.type]
        txt = f"{base}, {tour}"
        if d.get("temps_perdu_s", 0) >= 0.05:   # le temps perdu s'écrit avec son signe, sans « perdues »
            txt += f" : +{_number(d['temps_perdu_s'])} s"
        if d.get("points"):
            txt += f"{',' if ' : ' in txt else ' :'} +{d['points']}x"
        if "perte_de_controle" in m.tags:
            txt = f"Perte de contrôle, {tour}" + txt[len(f"{base}, {tour}"):]
        if "contact_probable" in m.tags and opp:
            txt += f", contact probable avec {opp}"
        if "choc_avec_degats" in m.tags:
            txt = f"Choc avec dégâts, {tour} : la voiture roule ensuite à {d['rythme_apres_pct']} % de son rythme"
            if "contact_probable" in m.tags and opp:
                txt = f"Contact probable avec {opp}, avec dégâts, {tour} : la voiture roule ensuite à " \
                      f"{d['rythme_apres_pct']} % de son rythme"
            if d.get("suite_s"):
                txt += f", puis lâche {d['suite_s']:.0f} s plus tard"
        if "suite_choc" in m.tags:
            txt += f", conséquence du choc du tour {d['choc_lap']}" if d.get("choc_lap") else ", conséquence du choc précédent"
        return txt + "."
    if m.type == "incident_evite":
        return f"{opp} part en incident {_number(d['ecart_s'])} s devant moi, {tour} : je l'évite."
    if m.type == "sortie_stand":
        if "mon_arret" in m.tags:
            txt = f"Sortie des stands, {tour}"
            if d.get("places_arret") is not None and m.position_before:
                txt += f" (P{m.position_before} avant l'arrêt)"
            sens = "derrière" if "attaque" in m.tags else "devant"
            txt += f" : je ressors {_number(d['ecart_sortie_s'])} s {sens} {opp}"
        else:
            sens = "devant" if "attaque" in m.tags else "derrière"
            txt = f"{opp} ressort des stands {_number(d['ecart_sortie_s'])} s {sens} moi, {tour}"
        if d["echange"] == "gagne":
            txt += " et je passe devant"
        elif d["echange"] == "perdu":
            txt += " et il passe devant"
        else:
            txt += ", bataille sans échange"
        if m.position_after:
            txt += f", P{m.position_after}"
        return txt + "."
    if m.type == "arrivee":
        sens = "devant" if d["devant"] else "derrière"
        return f"Arrivée serrée : je finis {_number(d['ecart_s'], 3)} s {sens} {opp}, P{m.position_after}."
    return LABELS.get(m.type, m.type)


def summary(result: dict) -> str:
    r = result["race"]
    lines = [f"Course : départ P{r['grid_position']}, arrivée P{r['finish_position']}, "
             f"{r['laps']} tours, tour de référence {r['ref_lap_s']:.1f} s.",
             f"{len(result['moments'])} moments, {len(result['clips'])} clips "
             f"({sum(c['duration_s'] for c in result['clips']):.0f} s au total)."]
    for m in result["moments"]:
        mm, ss = divmod(int(m["peak_s"]), 60)
        lines.append(f"  {mm:3d}:{ss:02d}  [{m['score']:3d}] {m['label']:<20} {m['description']}")
    return "\n".join(lines)
