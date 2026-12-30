"""Événements de ma course (`events.json`) : docs/format-events.md.

Écrit par la brique `iretro.events` (appelée par l'extraction, `course_data`), lu par les pages de
l'appli et le montage (étapes suivantes de la centralisation).

Versions : 1.0 = première version (20/12/2026). 1.1 = ma réaction à l'incident d'une autre voiture
(`my_reaction`, `cost_s`, type `nearby_incident`), l'événement cause (`caused_by`) et d'où vient le
jugement (`sources`) ; inconnus (null) dans un fichier 1.0. 1.2 = le verdict d'iRacing tour par tour
qualifie mes fautes (source `iracing`, détails `iracing_events` et `replay_kind`) ; rien à compléter.
1.3 = attaque et défense probables par virage, côte à côte (types `attack`, `defense`, `side_by_side`),
champs `corner`, `confidence` et `children` (moments d'une bataille, qui n'a plus de rôle global) ;
null, "measured" et [] dans un fichier plus ancien. 1.4 = mes tours (`laps`) : pression, part du tour
gênée, tour à l'air libre ; null dans un fichier plus ancien. 1.5 = `counted` : un dépassement fait ou
subi compte-t-il comme tel (pas pendant mon incident, pas sur une voiture déjà en perdition) ; null
dans un fichier plus ancien. 1.6 = règles tranchées le 21/12 (tête-à-queue = incident, fautes dès que
chaque voiture a pris son rythme, une seule fenêtre autour de ma faute, contact, seuil de la voiture
en perdition, dégâts après un contact, réaction inconnue) et nouveaux réglages dans `settings` ; rien
à compléter dans un fichier 1.5. 1.7 = ma réaction mesurée jusqu'à ce que je passe la voiture, pas
seulement là où elle a perdu le contrôle ; rien à compléter dans un fichier 1.6.
1.8 = contact probable jugé à la distance réelle (moins d'une longueur, vrai ralentissement, voiture
pas seulement croisée) et ses réglages ; rien à compléter dans un fichier 1.7.
1.9 = une faute à 0,0 s perdue dans un tour où iRacing n'a rien noté n'est plus un événement ; rien à
compléter dans un fichier 1.8.
1.10 = côte à côte jugé à une longueur de voiture en mètres (`settings.side_by_side_m`, au lieu de
`side_by_side_s`) ; rien à compléter dans un fichier 1.9.
1.11 = contacts comptés par iRacing dans la télémétrie (détail `incident_points`) ; rien à compléter dans
un fichier 1.10.
1.12 = deux batailles face au même pilote que l'écart a coupées en deux n'en font plus qu'une
(`settings.battle_join_s`) ; rien à compléter dans un fichier 1.11.
1.13 = virages ratés seul (`mistake` avec `corner`), d'après l'analyse ; rien à compléter dans un fichier 1.12.
1.14 = ma sortie de piste ou mon erreur en évitant un incident est causée par lui (`caused_by`) ; rien à compléter
dans un fichier 1.13.
1.15 = ma vitesse habituelle à chaque endroit ne compte un tour qu'une fois (un arrêt après un accident n'y passe plus pour
l'habitude), et un contact qu'iRacing compte en deux fois (`settings.loss_points`) ; rien à compléter dans un fichier 1.14.
1.16 = ni drapeau à damier ni arrivée dans une course que je quitte avant la fin ; rien à compléter dans un fichier 1.15.
1.17 = une voiture qui a moins de trois tours est jugée face à celles de sa classe (accident des premiers tours), et ma
vitesse autour d'un arrêt au stand n'est plus une faute ni une réaction ; rien à compléter dans un fichier 1.16.
1.18 = quand la piste change en cours de course (pluie, piste qui sèche), mes virages ne se comparent qu'aux passages faits sur une
piste dans le même état (`settings.track_change`), et la télémétrie ne juge ma réaction que face à au moins 5 autres tours
(`settings.reaction_telemetry_laps`) ; rien à compléter dans un fichier 1.17.
1.19 = quand la piste change, la vitesse habituelle de chaque voiture est celle de la piste du moment : rouler lentement sous la
pluie n'est plus un ralentissement, ni des dégâts ; rien à compléter dans un fichier 1.18.
1.20 = sans le verdict d'iRacing, le compteur d'incidents de ma télémétrie qualifie mes fautes ; rien à compléter dans un fichier 1.19.
1.21 = une voiture perdue de vue un instant (connexion instable) roule toujours : dépassements, batailles, côte à côte et pression
la suivent, et garée à son stand elle ne compte qu'un arrêt ; rien à compléter dans un fichier 1.20.
"""
from __future__ import annotations

from .. import compat
from .core import Format


def _upgrade(doc: dict) -> dict:
    # 1.0 → 1.1 : données utilisées, réaction et cause inconnues (le fichier 1.0 n'avait que le replay)
    doc.setdefault("sources", ["replay"])
    doc.setdefault("laps", None)   # 1.3 → 1.4 : mes tours, inconnus avant
    for e in compat.as_list(doc.get("events")):
        if isinstance(e, dict):
            for key in ("my_reaction", "cost_s", "caused_by"):
                e.setdefault(key, None)
            e.setdefault("sources", ["replay"])
            # 1.2 → 1.3 : virage, confiance et moments d'une bataille, inconnus avant
            e.setdefault("corner", None)
            e.setdefault("confidence", "measured")
            e.setdefault("children", [])
            e.setdefault("counted", None)   # 1.4 → 1.5 : inconnu avant
    return doc


EVENTS = Format(name="iretro.events", version="1.21", filename="events.json", page="format-events.md",
                upgrade=_upgrade)


# Ce que les pages ne montrent pas seul : l'attaque et la défense probables (graphique des tours), le
# côte à côte (pas encore de place dans l'appli), l'incident d'une voiture proche sans réaction de ma
# part (pas un incident pour moi).
HIDDEN_KINDS = ("attack", "defense", "side_by_side", "nearby_incident")


def _instant(e: dict) -> float:
    return e.get("peak_s") if e.get("peak_s") is not None else e.get("start_s") or 0.0


def _end(e: dict) -> float:
    return e.get("end_s") if e.get("end_s") is not None else _instant(e)


FAULT_KINDS = ("mistake", "off_track", "incident")


def shown_events(doc: dict | None) -> list[dict]:
    """Les événements qu'une page peut montrer (tous sauf HIDDEN_KINDS), dans l'ordre du fichier,
    chacun complété de ce que la lecture de `caused_by` en tire, pour toutes les pages :

    - `part_of` : l'événement montré, au bout de la chaîne des causes (une place perdue pendant
      l'incident qui suit mon choc appartient au choc), dont il est la conséquence ; None pour un
      événement montré seul. Une page le montre dans sa cause, jamais seul ;
    - pour une cause, `position_before` (la sienne, sinon celle de sa première conséquence) et
      `position_after` (la dernière connue, elle et ses conséquences comprises) : un incident évité
      me fait gagner la place de la voiture que je passe, l'incident qui suit mon choc me coûte des
      places ;
    - `time_lost_s` : temps perdu dans une faute et les fautes qui en découlent, sinon None.

    Rien n'est jugé ici : la règle est celle de la brique des événements. Copies : le document lu
    n'est pas modifié."""
    listed = [dict(e) for e in compat.as_list((doc or {}).get("events"))
              if isinstance(e, dict) and e.get("id") and e.get("kind") not in HIDDEN_KINDS]
    by_id = {e["id"]: e for e in listed}

    def root(e: dict) -> str | None:
        seen, cause = {e["id"]}, e.get("caused_by")
        top = None
        while cause in by_id and cause not in seen:
            top = cause
            seen.add(cause)
            cause = by_id[cause].get("caused_by")
        return top

    roots = {e["id"]: root(e) for e in listed}
    for e in listed:
        chain = sorted((c for c in listed if roots[c["id"]] == e["id"]), key=_instant)
        own_lost = (e.get("details") or {}).get("time_lost_s")
        if e.get("position_before") is None:
            e["position_before"] = next((c["position_before"] for c in chain if c.get("position_before") is not None), None)
        known = [(_end(e), e["position_after"])] if e.get("position_after") is not None else []
        known += [(_instant(c), c["position_after"]) for c in chain if c.get("position_after") is not None]
        if known:
            e["position_after"] = max(known, key=lambda k: k[0])[1]
        lost = [x for x in [own_lost] + [(c.get("details") or {}).get("time_lost_s") for c in chain
                                          if c.get("kind") in FAULT_KINDS] if x is not None]
        e["time_lost_s"] = round(sum(lost), 2) if lost and e.get("kind") in FAULT_KINDS else own_lost
    for e in listed:
        e["part_of"] = roots[e["id"]]
    return listed
