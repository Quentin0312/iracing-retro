"""Le verdict d'iRacing tour par tour qualifie mes fautes (règle 3 de la conception du 20/12/2026).

Le replay trouve le moment (où, quand, combien de temps perdu) ; iRacing dit ce que c'était, pour
le tour où il a eu lieu (`iracing_laps.json`, brique `iracing_laps`) :

- contact avec une voiture, contact avec le mur ou un objet, perte de contrôle : incident ;
- sortie de piste seule : sortie de piste ;
- rien de noté : erreur (je perds du temps seul, sans sortir), ou rien du tout si elle n'a rien coûté.

Le verdict est par tour, pas par moment : avec plusieurs fautes dans le même tour, il qualifie la
plus grave (score le plus haut) ; les autres gardent le jugement du replay, sauf dans un tour où
iRacing n'a rien noté (toutes deviennent des erreurs). Sans verdict pour le tour (fichier absent,
tour non rapproché), les points d'incident que compte ma télémétrie en tiennent lieu, faute par faute
(`impacts.count_points`) ; sans elle, le jugement du replay reste.

Un contact avec une voiture noté par iRacing dans mon tour et dans le sien, au moment où je passe
son incident, est un contact (règle 1, heuristique) : ma réaction devient `contact`.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from .. import compat
from ..iracing_laps import INCIDENT_EVENTS, for_race, lap_ending_at
from ..trace import Trace
from . import reaction

MY_FAULTS = ("incident", "off_track", "mistake")   # mes fautes : incident, sortie de piste, erreur (Vocabulaire)
CONTACT_EVENTS = ("contact", "car_contact", "lost_control")   # incident au sens d'iRacing (Vocabulaire)
TYPE_OF_VERDICT = {"incident": "incident", "off_track": "off_track", "nothing": "mistake"}


def laps_of_car(trace: Trace, doc: dict | None, car: int) -> list[tuple[float, float, dict]]:
    """Les tours d'une voiture dans le replay, chacun avec son verdict d'iRacing : (début, fin, tour).
    Rapprochés par l'heure du passage de la ligne, comme l'extraction (`iracing_laps.lap_ending_at`)."""
    official = for_race(doc, trace.subsession_id).get(compat.to_int((trace.drivers.get(car) or {}).get("UserID")))
    if not official:
        return []
    out, prev = [], float("-inf")
    last = max((x for x in trace.dist[car] if x is not None), default=0.0)
    for n in range(1, int(last) + 1):
        t1 = trace.time_at_dist(car, float(n))
        if t1 is None:
            continue
        lap = lap_ending_at(official["laps"], t1)
        if lap is not None:
            out.append((prev, t1, lap))
        prev = t1
    return out


def lap_at(laps: list[tuple[float, float, dict]], time_s: float) -> dict | None:
    return next((lap for a, b, lap in laps if a < time_s <= b), None)


def noted(lap: dict) -> list[str]:
    return [e for e in lap.get("events") or [] if e in INCIDENT_EVENTS]


def verdict_of(lap: dict) -> str:
    events = noted(lap)
    if any(e in CONTACT_EVENTS for e in events):
        return "incident"
    return "off_track" if "off_track" in events else "nothing"


def _judged(e, lap: dict) -> None:
    e.evidence["iracing_events"] = noted(lap)
    if "iracing" not in e.sources:
        e.sources.append("iracing")


def qualify_contacts(trace: Trace, events: list, doc: dict | None) -> bool:
    """Contact noté par iRacing (heuristique : le verdict est par tour, il ne dit ni avec qui ni
    quand) : quand je passe l'incident d'une voiture, un contact voiture noté dans mon tour et dans
    le sien, sans autre faute de ma part dans mon tour qui l'expliquerait, est un contact entre
    nous (règle 1). À appliquer avant `causes.link_causes`, qui recopie la réaction de l'incident
    sur ses conséquences. Note aussi le verdict du tour de chacun de mes contacts probables : sans
    contact voiture noté, la place gagnée sur cette voiture ne fait pas partie d'un contact. Vrai si
    le verdict a servi."""
    mine = laps_of_car(trace, doc, trace.player)
    if not mine:
        return False
    faults = [e for e in events if e.type in MY_FAULTS]
    for f in faults:   # mon contact probable face au verdict de son tour (causes.contact_confirmed)
        lap = lap_at(mine, f.peak_s)
        if "probable_contact" in f.tags and lap is not None:
            _judged(f, lap)
            if "car_contact" not in noted(lap) and "incident_points" not in f.evidence:   # contredit : ni la faute ni la place gagnée ne sont un contact
                f.my_reaction = None
    for e in events:
        if e.my_reaction == reaction.CONTACT or e.opponent is None or not e.incident_window:
            continue
        a = e.incident_window[0]
        lap = lap_at(mine, a)
        theirs = lap_at(laps_of_car(trace, doc, e.opponent), a)
        if lap is None or theirs is None or "car_contact" not in noted(lap) or "car_contact" not in noted(theirs):
            continue
        if any(lap_at(mine, f.peak_s) is lap and (f.opponent not in (None, e.opponent) or "incident_points" in f.evidence)
               for f in faults):
            continue   # mon contact du tour est déjà une autre de mes fautes : avec une autre voiture, ou daté par la télémétrie
        e.my_reaction = reaction.CONTACT
        _judged(e, lap)
    return True


def not_judged(e) -> bool:
    """Contact probable, dégâts ou suite de dégâts : ni le temps perdu ni les points d'incident ne disent ce qu'est cette
    faute (un contact léger ne coûte rien et vaut 0 point)."""
    return bool({"probable_contact", "damage", "after_damage"} & set(e.tags))


def costs_nothing(e) -> bool:
    """Ma faute n'a rien coûté : 0,0 s perdue, sans contact probable, ni dégâts, ni suite de dégâts."""
    return e.type in MY_FAULTS and e.details.get("time_lost_s") == 0 and not not_judged(e)


def costless_faults(trace: Trace, faults: list, doc: dict | None) -> list:
    """Mes fautes à 0,0 s perdue qu'iRacing n'a pas notées : pas des événements, une erreur, c'est du temps perdu
    (décision de Quentin du 22/12, écart N°22). Il n'a rien noté : ni dans leur tour (verdict), ni à défaut pour la
    faute (`Event.counted_points`). Sans l'un ni l'autre, la faute reste."""
    mine = laps_of_car(trace, doc, trace.player)
    out = []
    for e in filter(costs_nothing, faults):
        lap = lap_at(mine, e.peak_s)
        if (noted(lap) if lap is not None else e.counted_points) == []:
            out.append(e)
    return out


def qualify_faults(trace: Trace, events: list, doc: dict | None, known: list | tuple = ()) -> bool:
    """Le type de mes fautes selon le verdict d'iRacing de leur tour (en place), à défaut selon les points comptés pour
    elles (`_qualify_by_points`). `known` : mes fautes déjà jugées, à qui va le verdict de leur tour. Vrai si le verdict
    a servi."""
    mine, judged = laps_of_car(trace, doc, trace.player), {e.lap for e in known}
    groups: dict[int, list] = {}
    for e in events:
        if e.type not in MY_FAULTS:
            continue
        lap = lap_at(mine, e.peak_s)
        if lap is None:
            _qualify_by_points(e)
        elif e.lap not in judged:
            groups.setdefault(id(lap), []).append((lap, e))
    for group in groups.values():
        lap = group[0][0]
        v = verdict_of(lap)
        # le contact compté par la télémétrie est celui que le tour note, quelle que soit sa gravité
        worst = max(group, key=lambda x: ("incident_points" in x[1].evidence, x[1].score))[1]
        for _, e in group:
            if not (e is worst or v == "nothing"):
                continue   # le verdict du tour qualifie la plus grave ; les autres gardent le replay
            if "incident_points" in e.evidence and v != "incident":
                continue   # compté par iRacing juste après la ligne, donc noté au tour suivant : reste un contact
            if TYPE_OF_VERDICT[v] != e.type:
                e.iracing_type = TYPE_OF_VERDICT[v]
                e.evidence["replay_kind"] = e.type
            _judged(e, lap)
    return bool(mine)


def _qualify_by_points(e) -> None:
    """Ma faute selon les points qu'iRacing a comptés pour elle (`Event.counted_points`) : 2 ou plus d'un coup, un incident ;
    1, une sortie de piste. Un point compté juste après un autre peut aussi être l'étape d'une perte de contrôle (1 puis 2) :
    un incident du replay le reste. Aucun point ne change pas ma faute : iRacing ne recompte pas une sortie qui en suit une
    autre de près."""
    rises = e.counted_points
    if not rises or not_judged(e):
        return
    lost = any(r.points > 1 for r in rises)
    alone = len(rises) == 1 and rises[0].total == 1
    v = "incident" if lost or (e.type == "incident" and not alone) else "off_track"
    if v != e.type:
        e.iracing_type, e.evidence["replay_kind"] = v, e.type
    e.evidence["iracing_events"] = list(dict.fromkeys("lost_control" if r.points > 1 else "off_track" for r in rises))
    if "telemetry" not in e.sources:
        e.sources.append("telemetry")
