"""Mes fautes : erreurs, sorties de piste et incidents (contact, dégâts, perte de contrôle), d'après
mes ralentissements (`slowdowns.py`). Le verdict d'iRacing les qualifie ensuite (`verdict.py`).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import IN_PIT_STALL, Trace
from . import reaction
from .event import Event
from .laps import Proximity
from .neighbours import apart_m
from .race import Race, lap_of
from .settings import Settings
from .slowdowns import fault_windows, loss_of_control_onset
from .track import usual_corner_times
from .verdict import MY_FAULTS


def contact_car(trace: Trace, race: Race, s: Settings, onset: int) -> int | None:
    """Voiture avec laquelle j'ai probablement eu un contact quand j'ai perdu le contrôle.

    Le replay ne montre aucun choc (positions quatre fois par seconde) : le contact se déduit de ce
    qu'il exige. Deux voitures ne se touchent que si elles se chevauchent en longueur, à moins de
    contact_length_m l'une de l'autre. Regardé de 1 s avant ma perte de contrôle (onset) à 0,3 s
    après : une voiture qui me rattrape ensuite en est la conséquence, pas la cause. Et une voiture
    que je croise sans que l'écart ralentisse (elle est arrêtée ou presque, le chevauchement dure
    moins de contact_pass_s) n'a pas été touchée : un choc à cette vitesse relative nous freinerait
    l'un par l'autre. À n'appeler que pour une faute où je perds vraiment de la vitesse.

    Limites : un choc léger, sans vrai ralentissement, ou un choc qui suit un long freinage n'est pas
    vu comme un contact : les chercher ramènerait les faux contacts mesurés (courses 1, 3, 4 et 7). Et
    des roues dehors à côté d'une voiture, suivies à moins de 3 s d'une faute seul, passent pour un
    contact : chercher seulement autour du ralentissement manquerait un vrai (course 3, tour 4)."""
    me, t = trace.player, trace.t
    t0 = t[onset]
    best_car, best = None, s.contact_length_m
    for c in trace.cars:
        if c == me:
            continue
        seen = [(t[k], d) for k in range(trace.index_at(t0 - 1.0), len(t)) if t[k] <= t0 + 0.6
                and (d := apart_m(trace, race, c, k)) is not None]
        inside = [i for i, (tk, _) in enumerate(seen) if tk <= t0 + 0.3]
        if not inside:
            continue
        i = min(inside, key=lambda i: abs(seen[i][1]))
        near = abs(seen[i][1])
        # l'écart juste après : s'il ne défile plus, nous nous sommes arrêtés l'un contre l'autre
        a, b = seen[i], seen[min(len(seen) - 1, i + 1)]
        closing = abs(b[1] - a[1]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
        if closing * s.contact_pass_s > 2 * s.contact_length_m:
            continue   # croisée trop vite pour s'être touchés (au-dessous, un relevé tombe toujours dans le chevauchement)
        if near <= best:
            best_car, best = c, near
    return best_car


def follows_damage(prev: Event, m: Event, ref_lap_s: float, s: Settings) -> bool:
    """Ma faute `m` est la suite des dégâts de ma faute précédente `prev` (décision du 21/12) : à au
    plus 1,5 tour de référence, la voiture encore lente juste avant (sous `damage_ratio` de son
    rythme habituel ; rythme inconnu : encore lente), et sans autre cause visible (un nouveau contact
    avec une voiture a sa propre cause)."""
    before = m.details.get("pace_before_pct")
    return ("damage" in prev.tags and "probable_contact" not in m.tags
            and m.peak_s - prev.peak_s <= ref_lap_s * 1.5
            and (before is None or before < s.damage_ratio * 100))


def first_markers(times: list[float], s: Settings) -> list[float]:
    """Les marqueurs d'une voiture sans leurs répétitions : le relevé du replay retombe sur le même incident
    toutes les 5 s environ (4 courses du Red Bull Ring, 23/12), un choc y donnait deux incidents."""
    return [b for a, b in zip([float("-inf"), *times], times) if b - a > s.marker_repeat_s]


def detect_my_incidents(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]]) -> list[Event]:
    """Mes erreurs, sorties de piste et incidents (vocabulaire validé le 20/12).

    Erreur = je perds du temps seul sur la piste ; sortie de piste = roues dehors ;
    incident = contact, dégâts ou perte de contrôle. Un tête-à-queue (vitesse sous spin_ratio) est
    toujours un incident pour le replay, avec l'étiquette « lost_control », même sans verdict
    d'iRacing (décision du 21/12, écart N°5) ; quand le verdict du tour existe, il reste prioritaire
    (`verdict.qualify_faults`). Le moment commence quand je perds le contrôle, pas quand je suis déjà
    arrêté. Les dégâts sont notés aussi après un contact (écart N°19) : la faute qui suit en est la
    suite."""
    me, t = trace.player, trace.t
    out = []
    for inc, (k0, window) in zip(incidents.get(me, []), fault_windows(trace, s, incidents.get(me, []))):
        b = inc["b"]
        t0 = t[k0]
        lost = inc["time_lost_s"]
        # des roues dehors sans perte de vitesse ne disent rien d'un choc : il faut un vrai ralentissement
        opp = contact_car(trace, race, s, k0) if inc["slow"] or inc.get("damage") else None
        spin = inc["min_speed_ratio"] < s.spin_ratio
        big = lost >= 3 or spin
        if inc.get("damage"):  # choc qui abîme la voiture, même s'il coûte peu sur le moment
            typ, score = "incident", int(min(95, 80 + (lost + inc["time_lost_after_s"]) * 2))
        elif big:
            typ = "incident" if opp is not None or spin else ("off_track" if inc["off_track"] else "mistake")
            score = int(min(95, 75 + lost * 2))
        elif inc["off_track"]:
            typ, score = "off_track", int(min(70, 45 + lost * 5))
        else:
            typ, score = "mistake", int(min(65, 40 + lost * 5))
        if opp is not None:   # un contact probable n'est jamais une erreur ni une sortie de piste seule
            typ = "incident"
        tags = []
        if opp is not None:
            tags.append("probable_contact")
        if inc.get("damage"):
            tags.append("damage")
        if spin and opp is None:
            tags.append("lost_control")
        # Contact avec une voiture qui avait perdu le contrôle avant moi : l'incident est né du sien (règle 1)
        born = opp is not None and any(loss_of_control_onset(trace, opp, x, s) < k0 and x["end"] >= t0 - 1.0
                                       for x in incidents.get(opp, []))
        out.append(Event(typ, t0 - 6, t[b] + 5, t0, score, lap=lap_of(trace, k0), opponent=opp,
                         tags=tags, my_reaction=reaction.CONTACT if born else None,
                         incident_window=window,
                         details={"time_lost_s": lost, "min_speed_pct": int(inc["min_speed_ratio"] * 100),
                                  "off_track": inc["off_track"],
                                  "pace_after_pct": None if inc.get("pace_after") is None else int(inc["pace_after"] * 100),
                                  "pace_before_pct": None if inc.get("pace_before") is None else round(inc["pace_before"] * 100),
                                  "time_lost_after_s": inc.get("time_lost_after_s", 0.0)},
                         position_before=race.standing.position(me, trace.index_at(t0 - 2)),
                         position_after=race.standing.position(me, trace.index_at(t[b] + 4))))
    # Un incident qui survient alors que la voiture est déjà abîmée en est la suite
    for prev, m in zip(out, out[1:]):
        if follows_damage(prev, m, race.ref_lap_s, s):
            m.tags.append("after_damage")
            if m.type in ("mistake", "off_track") and m.score >= 75:  # la roue abîmée lâche : dégâts, donc incident
                m.type = "incident"
            if m.type == "incident" and "lost_control" in m.tags:   # sa cause est connue : les dégâts
                m.tags.remove("lost_control")
            m.details["damage_lap"] = prev.lap
            prev.details["failure_after_s"] = round(m.peak_s - prev.peak_s, 1)
    # Marqueurs d'incident du replay sans voiture connue : ils confirment un incident détecté
    for m in out:
        if any(car is None and m.start_s <= mt <= m.end_s for mt, car in trace.markers):
            m.tags.append("replay_marker")
            m.score = min(100, m.score + 5)
    # Compteur d'incidents (données en direct uniquement) et marqueurs du replay
    covered = [(m.start_s, m.end_s) for m in out]
    extra = []
    prev = None
    for k, n in enumerate(trace.incident_count):
        if n is not None and prev is not None and n > prev:
            extra.append((t[k], {"incident_points": n - prev}))
        if n is not None:
            prev = n
    for mt in first_markers([mt for mt, car in trace.markers if car == me and race.racing(me, mt)], s):
        extra.append((mt, {"replay_marker": True}))
    for tt, det in extra:
        k = trace.index_at(tt)
        if not race.racing(me, tt) or trace.surface[me][k] == IN_PIT_STALL or any(a <= tt <= b for a, b in covered):
            continue        # à mon stand, rien n'arrive en course (marqueur une minute après un abandon, 24/12)
        out.append(Event("incident", tt - 6, tt + 6, tt, 65, lap=lap_of(trace, k),
                         details=det))
        covered.append((tt - 6, tt + 6))
    return out


def detect_missed_corners(trace: Trace, race: Race, s: Settings, events: list[Event], analyse: dict | None,
                          stops: list[dict]) -> list[Event]:
    """Mes virages ratés seul : au moins missed_corner_loss_s de plus que mon temps habituel dans ce virage, aucune
    voiture à moins de missed_corner_gap_s en piste (même un attardé, ou un leader qui me prend un tour). Trop peu
    ralenti pour `detect_my_incidents` (60 % de la vitesse habituelle) : sur 14 courses, aucune erreur n'y est
    trouvée. Virages de l'analyse de performance, hors premier tour, sortie de piste vue par le replay et stand. Celui où iRacing m'a
    compté un incident en est un aussi, bien que son passage ne soit pas propre : c'est la faute la plus sûre.

    N'en est pas un le virage qu'autre chose explique : une faute, un incident évité, un autre virage raté ou mon
    arrêt au stand, jusqu'à missed_corner_calm_s après (j'arrive encore lent au suivant), ni aucun virage après
    des dégâts, toute la fin de course se comparant à des tours roulés avec une voiture saine.
    Seul events.json les connaît : le montage ne les filme pas."""
    if not analyse:
        return []
    me, proximity = trace.player, Proximity(trace)
    usual = usual_corner_times(analyse, trace.track)
    explained = [(e.start_s, float("inf") if "damage" in e.tags else e.end_s) for e in events if e.type in MY_FAULTS
                 or (e.type == "avoidance" and e.my_reaction != reaction.NONE)]
    explained += [(st["entry_s"] - s.pit_margin_s, st["exit_s"]) for st in stops if st["car_idx"] == me]
    out: list[Event] = []
    for p in sorted(analyse.get("passages") or [], key=lambda p: p.get("debut_s") or 0.0):
        ref, a, b = usual.get((p["virage"], p["tour"])), p.get("debut_s"), p.get("fin_s")
        if p["tour"] == 1 or p.get("hors_piste") or p.get("stand") or ref is None:
            continue
        cost = p["temps_s"] - ref
        if cost < s.missed_corner_loss_s or any(x <= b and y + s.missed_corner_calm_s >= a for x, y in explained):
            continue
        ka, kb = trace.index_at(a), trace.index_at(b)
        if any(proximity.near(k, s.missed_corner_gap_s, race.ref_lap_s) for k in range(ka, kb + 1)):
            continue
        explained.append((a, b))
        out.append(Event("mistake", a, b, (a + b) / 2, int(min(65, 40 + cost * 5)), lap=p["tour"],
                         details={"time_lost_s": round(cost, 1)},
                         position_before=race.standing.position(me, ka), position_after=race.standing.position(me, kb),
                         cost_s=cost, corner=p["virage"], incident_window=(a, b)))
    return out
