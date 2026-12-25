"""Mes belles actions d'une course, choisies dans `events.json` : l'extrait qui montre chacune, et ce
qu'elle vaut (`rank`). Seule définition, pour « Mes moments », le lecteur d'Une course et La semaine.

Ce qui est gardé (`actions`) :
  - un dépassement qui compte (`counted`), ou une voiture en perdition passée en évitant son incident.
    Repris par le même pilote avant la fin de l'extrait, il finirait sur la place perdue : c'est leur
    bataille qui est montrée. Pendant l'extrait d'un départ montré, c'est le départ qui le montre ;
  - un incident évité, sans faute de ma part à ce moment-là (`_caught`) ; deux voitures
    du même accident n'en font qu'un ;
  - une bataille où il se passe quelque chose (côte à côte, place échangée, ou attaque dans le dernier
    tour : un pilote resté derrière moi n'est jamais à l'image), sans faute de ma part dans l'extrait. Rouler derrière quelqu'un, c'est de la pression, pas une action. Quand
    elle finit par mon dépassement, c'est le dépassement qui est montré, avec la bataille en petit plus ;
  - un départ qui me fait gagner des places ;
  - une arrivée serrée.

Ce que vaut une action (`worth`) : les places gagnées côte à côte et gardées, puis le temps passé côte à
côte. Une bataille où je reste derrière ne vaut donc jamais une place gagnée, aussi longue soit-elle. Une
voiture passée sans jamais avoir été à côté d'elle s'est arrêtée, élargie ou a calé : la place est donnée,
pas gagnée (vérifié sur les vidéos du Red Bull Ring et d'Oulton Park, 23/12). Bibliothèque standard seulement.
"""
from __future__ import annotations

from .formats.events import FAULT_KINDS, shown_events

MOMENT_LONG_S = 25.0         # un extrait ne dépasse guère 25 s…
AVANT_PIC_S, APRES_PIC_S = 15.0, 10.0   # … de 15 s avant l'instant fort à 10 s après
BATTLE_JOIN_S = 10.0         # deux batailles face au même pilote à moins de 10 s n'en font qu'une (comme la frise)
SIDE_MARGIN_S = 5.0          # une bataille se montre à son plus long côte à côte, 5 s avant et après
SIDE_BEFORE_PASS_S = 15.0    # le côte à côte d'un dépassement : dans les 15 s d'avant
PASS_SEEN_S = 0.5            # la voiture en perdition se voit juste avant que je la passe
AFTER_PEAK_S, BEFORE_FAULT_S = 2.0, 2.0   # un extrait s'arrête avant ma faute qui suit, mais montre l'action
# L'extrait montré (`clip_window`) : l'action arrive vite (Quentin, 22/12 : « il faut attendre longtemps »).
# L'appli le joue tel quel, sans rien ajouter.
CLIP_LEAD_S = 3.0            # avant que l'action commence : le côte à côte, l'ennui de la voiture évitée
PASS_LEAD_S, PASS_LEAD_MAX_S = 4.0, 8.0   # avant l'instant où je passe : au moins, au plus
DODGE_LEAD_S = 5.0           # une voiture en perdition passée : son ennui commence un peu avant
START_LEAD_S = 2.0           # les feux s'éteignent
FINISH_LEAD_S = 5.0
ATTACK_LEAD_S = 6.0          # bataille sans côte à côte : autour de son instant fort
CLIP_TAIL_S = 4.0            # après l'instant fort
SIDE_TAIL_S = 3.0            # après un côte à côte de bataille
SAME_MOMENT_S = 5.0          # même accident, ou même moment étoilé : à moins de 5 s
SAME_PASS_S = 1.0            # deux voitures passées d'un coup : à moins de 1 s
# L'extrait de La semaine (`story_window`) : comment l'action se construit, un minimum, et comment elle se
# termine (Quentin, 23/12).
BUILD_LEAD_S = 7.0           # avant le côte à côte, ou l'instant où je passe : le virage d'avant, où l'action se prépare
                             # (son point de corde est 1 à 8 s avant pour 9 de mes 12 places gagnées, 14 courses)
BUILD_LEAD_MAX_S = 12.0      # avant l'instant où je passe, au plus : au-delà, on attend
SIDE_JOIN_S = 5.0            # deux côte à côte avec la même voiture à moins de 5 s : la même passe d'armes
PASS_TAIL_S = 6.0            # après le côte à côte d'un dépassement : la voiture se range derrière moi (vu sur 5 vidéos ;
                             # à 3 s, son nez est encore au niveau de mes roues arrière)
CORNER_WAIT_S = 3.0          # un virage dont la corde suit de si près la fin de l'extrait en fait partie : il pourrait y
                             # reprendre sa place (Quentin, 23/12)…
CORNER_EXIT_S = 1.5          # … l'extrait va jusqu'à sa sortie, où je suis toujours devant
WON_SIDE_S = 1.0             # côte à côte moins longtemps que ça, la voiture passée roulait bien plus lentement (seule dans
                             # le gravier, vu au Red Bull Ring) : la place est donnée
SPOILED_S = 20.0             # ma faute ou la place reperdue si peu après l'extrait : c'est comme ça que le duel finit
SIDE_TO_PASS_S = 8.0         # un côte à côte qui finit par ma place gagnée peu après la montre aussi


def is_fault(e: dict) -> bool:
    """Une faute qui gâche une belle action. Un virage raté seul (`corner`) coûte trop peu pour cela."""
    return e.get("kind") in FAULT_KINDS and e.get("corner") is None


def peak_of(e: dict) -> float:
    return e["peak_s"] if e.get("peak_s") is not None else e["start_s"]


def rival_of(e: dict) -> int | None:
    return (e.get("opponent") or {}).get("car_idx")


def join_battles(events: list[dict]) -> list[dict]:
    """Mes batailles, celles face au même pilote réunies quand elles se suivent de près : le début et la
    fin du groupe, tous ses moments, et l'identité de la mieux notée."""
    groups: list[dict] = []
    for e in sorted((e for e in events if e.get("kind") == "battle"), key=lambda e: e["start_s"]):
        g = next((g for g in groups if rival_of(g) == rival_of(e) and e["start_s"] <= g["end_s"] + BATTLE_JOIN_S), None)
        if g is None:
            groups.append(dict(e, children=list(e.get("children") or []), changes=0))
            g = groups[-1]
        else:
            joined = {"start_s": g["start_s"], "end_s": max(g["end_s"], e["end_s"]), "changes": g["changes"],
                      "children": g["children"] + list(e.get("children") or []),
                      "tags": sorted({*(g.get("tags") or []), *(e.get("tags") or [])})}
            if (e.get("score") or 0) > (g.get("score") or 0):
                g.update(e)
            g.update(joined)
        g["changes"] += (e.get("details") or {}).get("position_changes") or 0
    return groups


def _places(e: dict) -> tuple[int | None, int | None]:
    return e.get("position_before"), e.get("position_after")


def _side_s(m: dict) -> float:
    return m["side"]["end_s"] - m["side"]["start_s"] if m["side"] else 0.0


def _merge_same_passes(moments: list[dict]) -> list[dict]:
    """Deux voitures passées d'un coup se montrent avec les mêmes places et le même extrait : une seule action,
    celle du plus long côte à côte."""
    kept: list[dict] = []
    for m in sorted((m for m in moments if m["type"] == "overtake"), key=_side_s, reverse=True):
        if None in _places(m) or not any(_places(o) == _places(m) and abs(peak_of(o) - peak_of(m)) <= SAME_PASS_S for o in kept):
            kept.append(m)
    return [m for m in moments if m["type"] != "overtake" or m in kept]


def _longest_side(sides: list[dict]) -> dict | None:
    return max(sides, key=lambda s: s["end_s"] - s["start_s"], default=None)


def _last_lap_start(doc: dict) -> float | None:
    """Le début de mon dernier tour, si j'ai fini la course."""
    race = doc.get("race") or {}
    if race.get("finish_s") is None:
        return None
    known = next((lap.get("start_s") for lap in doc.get("laps") or [] if lap.get("n") == race.get("laps")), None)
    if known is not None:
        return known
    return race["finish_s"] - race["ref_lap_s"] if race.get("ref_lap_s") else None


def _lap_at(doc: dict, t: float) -> int | None:
    return next((lap.get("n") for lap in doc.get("laps") or [] if lap["start_s"] <= t < lap["end_s"]), None)


def _caught(avoided: dict, passed: dict, fault: dict) -> bool:
    """`passed` : mon dépassement tel que détecté, avant ce que ma sortie de piste m'a coûté ensuite. Ma faute dit que cet incident ne m'a pas épargné. Une faute finie avant l'instant fort n'a rien à
    y voir ; mordre l'herbe pour passer, en gagnant la place, c'est encore éviter."""
    before, after = passed.get("position_before"), passed.get("position_after")
    if fault["kind"] == "off_track" and before is not None and after is not None and after < before:
        return False
    return fault["start_s"] <= avoided["to_s"] and fault["end_s"] >= peak_of(avoided)


def actions(events_doc: dict | None) -> list[dict]:
    """Mes belles actions d'une course, dans l'ordre du temps : l'événement, plus `type`, la partie à
    montrer (`from_s`, `to_s`), la bataille qui a mené à un dépassement (`battle`) et le plus long côte
    à côte (`side`)."""
    every = [e for e in (events_doc or {}).get("events") or [] if e.get("start_s") is not None and e.get("end_s") is not None]
    listed = shown_events(dict(events_doc or {}, events=every))
    shown = [e for e in listed if e["part_of"] is None]
    detected = {e["id"]: e for e in every}
    sides = {e["id"]: e for e in every if e.get("kind") == "side_by_side"}
    attacks = {e["id"]: e for e in every if e.get("kind") == "attack"}
    lost = [(rival_of(e), peak_of(e)) for e in every if e.get("kind") == "overtaken"]
    faults = [(e["start_s"], e["end_s"]) for e in every if is_fault(e)]
    battles = join_battles(shown)
    out = []
    for e in shown:
        kind, peak = e["kind"], peak_of(e)
        passed = None
        extra: dict = {"battle": None, "side": None, "from_s": e["start_s"], "to_s": e["end_s"]}
        if kind == "overtake":
            avoided = e.get("counted") is False and e.get("my_reaction") in ("reaction", None)
            if e.get("counted") is False and not avoided:
                continue
            if not avoided and any(car == rival_of(e) and peak < t <= e["end_s"] for car, t in lost):
                continue   # il me repasse avant la fin de l'extrait
            extra["type"] = "avoidance" if avoided else "overtake"
            extra["battle"] = next((b for b in battles if rival_of(b) == rival_of(e)
                                    and b["start_s"] <= peak <= b["end_s"] + BATTLE_JOIN_S), None)
            before = [s for s in sides.values() if rival_of(s) == rival_of(e) and s["end_s"] >= peak - SIDE_BEFORE_PASS_S and s["start_s"] <= peak]
            extra["side"] = _longest_side(before)
            # le côte à côte qui mène au dépassement, pas forcément le plus long
            extra["approach_s"] = min((s["start_s"] for s in before if s["end_s"] >= peak - CLIP_LEAD_S), default=None)
        elif kind == "avoidance":
            extra["type"] = "avoidance"
            # l'instant fort est celui où je passe la voiture en perdition, pas le début de son ennui ;
            # sans place gagnée, celui où j'arrive à sa hauteur (l'écart qui nous séparait)
            extra["trouble_s"] = peak
            passed = next((c for c in listed if c["part_of"] == e["id"] and c["kind"] == "overtake" and rival_of(c) == rival_of(e)), None)
            if passed:
                extra.update(peak_s=max(peak, peak_of(passed) - PASS_SEEN_S), to_s=max(e["end_s"], passed["end_s"]))
            else:
                extra["peak_s"] = min(e["end_s"], peak + ((e.get("details") or {}).get("gap_s") or 0))
        elif kind == "start":
            if ((e.get("details") or {}).get("places_first_lap") or 0) <= 0:
                continue
            # l'extrait part des feux (`peak_s`) : la grille immobile d'avant n'a rien à montrer
            extra.update(type="start", from_s=peak, to_s=min(e["end_s"], peak + MOMENT_LONG_S))
            extra["last_gain_s"] = max((peak_of(o) for o in every if o.get("kind") == "overtake" and o.get("counted")
                                        and peak <= peak_of(o) <= extra["to_s"]), default=None)
        elif kind == "close_finish":
            extra["type"] = "finish"
        else:
            continue
        m = {**e, **extra}
        if m["type"] == "avoidance" and any(_caught(m, detected[(passed or e)["id"]], f) for f in every if is_fault(f)):
            continue   # pris dedans : cela reste dans les pages d'analyse
        after = min((f["start_s"] for f in every if is_fault(f) and peak_of(f) > peak_of(m)), default=None)
        if after is not None:
            m["to_s"] = min(m["to_s"], max(peak_of(m) + AFTER_PEAK_S, after - BEFORE_FAULT_S))
        out.append(m)
    passes: dict[str, list[float]] = {}
    for m in out:
        if m["type"] == "overtake" and m["battle"]:
            passes.setdefault(m["battle"]["id"], []).append(peak_of(m))
    # deux voitures du même accident : un seul incident évité, le mieux noté
    avoidances: list[dict] = []
    for m in sorted((m for m in out if m["type"] == "avoidance"), key=lambda m: -(m.get("score") or 0)):
        if any(abs(peak_of(k) - peak_of(m)) <= SAME_MOMENT_S for k in avoidances):
            out.remove(m)
        else:
            avoidances.append(m)
    out = _merge_same_passes(out)
    starts = [(m["from_s"], m["to_s"]) for m in out if m["type"] == "start"]
    out = [m for m in out if m["type"] != "overtake" or not any(a <= peak_of(m) <= z for a, z in starts)]
    last_lap_s = _last_lap_start(events_doc or {})
    for b in battles:
        side, peak = _longest_side([sides[c] for c in b["children"] if c in sides]), peak_of(b)
        last_lap = last_lap_s is not None and b["end_s"] > last_lap_s and "last_lap" in (b.get("tags") or [])
        # sans côte à côte ni place échangée, il faut que je l'attaque : derrière moi, il n'est jamais à l'image
        attack = max((attacks[c] for c in b["children"] if c in attacks and last_lap and peak_of(attacks[c]) >= last_lap_s),
                     key=lambda e: e.get("score") or 0, default=None)
        if not (side or b["changes"] or attack):
            continue
        if side:
            peak = peak_of(side)
            a, z = side["start_s"] - SIDE_MARGIN_S, side["end_s"] + SIDE_MARGIN_S
        else:
            if attack and not b["changes"]:
                peak = peak_of(attack)
            a, z = max(b["start_s"], peak - AVANT_PIC_S), min(b["end_s"], peak + APRES_PIC_S)
        if any(start <= z and end >= a for start, end in faults):
            continue
        # finie par mon dépassement, ou montrée au même instant que lui : c'est lui qu'on montre
        if any(t >= b["end_s"] - BATTLE_JOIN_S or a <= t <= z for t in passes.get(b["id"], [])):
            continue
        gain = min((peak_of(o) for o in every if side and o.get("kind") == "overtake" and o.get("counted") and rival_of(o) == rival_of(b)
                    and side["end_s"] < peak_of(o) <= side["end_s"] + SIDE_TO_PASS_S
                    and not any(start <= peak_of(o) + CLIP_TAIL_S and end >= a for start, end in faults)), default=None)
        # « dernier tour » vaut pour l'extrait montré, pas pour toute la bataille
        tags = [t for t in b.get("tags") or [] if t != "last_lap" or (last_lap and peak >= last_lap_s)]
        # la place d'une bataille n'est pas la sienne : elle change avec tout ce qui s'y passe
        out.append({**b, "type": "battle", "battle": b, "side": side, "gain_s": gain, "from_s": a, "to_s": z, "tags": tags,
                    "peak_s": peak, "lap": _lap_at(events_doc or {}, peak) or (side or b).get("lap"), "position_before": None, "position_after": None})
    return sorted(out, key=lambda m: (m["from_s"], m["id"]))


def clip_window(m: dict) -> tuple[float, float]:
    """L'extrait à montrer d'une action : quelques secondes avant qu'elle commence, un peu après son instant
    fort. Le choix des actions, lui, se fait sur `from_s` et `to_s`, plus larges."""
    kind, peak, side = m["type"], peak_of(m), m["side"]
    start, end = peak - PASS_LEAD_S, peak + CLIP_TAIL_S
    if kind == "start":
        # jusqu'à la dernière place gagnée ; si aucun dépassement n'a été relevé, tout l'extrait
        start = max(m["start_s"], peak - START_LEAD_S)
        end = m["to_s"] if m.get("last_gain_s") is None else m["last_gain_s"] + CLIP_TAIL_S
    elif kind == "finish":
        start = peak - FINISH_LEAD_S
    elif kind == "avoidance":
        start = m["trouble_s"] - CLIP_LEAD_S if m.get("trouble_s") is not None else peak - DODGE_LEAD_S
    elif kind == "battle" and m.get("gain_s") is not None:
        return side["start_s"] - CLIP_LEAD_S, m["gain_s"] + CLIP_TAIL_S
    elif kind == "battle":
        start, end = (side["start_s"] - CLIP_LEAD_S, side["end_s"] + SIDE_TAIL_S) if side else (peak - ATTACK_LEAD_S, end)
    elif m.get("approach_s") is not None:
        start = max(peak - PASS_LEAD_MAX_S, min(start, m["approach_s"] - CLIP_LEAD_S))
    return start, max(peak, min(end, m["to_s"] + BEFORE_FAULT_S))


def _duel_span(every: list[dict], car: int | None, t: float) -> tuple[float, float]:
    """Le côte à côte avec cette voiture autour de l'instant où je la passe, du premier au dernier quand
    ils se suivent de près ; (t, t) quand je l'ai passée d'un coup."""
    start = end = t
    sides = sorted((e["start_s"], e["end_s"]) for e in every if e.get("kind") == "side_by_side" and rival_of(e) == car)
    for a, z in reversed(sides):
        if a <= t and z >= start - SIDE_JOIN_S:
            start = min(start, a)
    for a, z in sides:
        if z >= t and a <= end + SIDE_JOIN_S:
            end = max(end, z)
    return start, end


def _pass_end(every: list[dict], car: int | None, t: float, apexes: list[float]) -> float:
    """Quand un dépassement est fini à l'image : la voiture n'est plus à côté de moi, elle est derrière,
    et l'est encore à la sortie du virage qui vient tout de suite. Sans aller jusqu'à ma faute qui suit."""
    start, end = _duel_span(every, car, t)
    if start == end:
        return t + CLIP_TAIL_S
    fault = min((e["start_s"] for e in every if is_fault(e) and peak_of(e) > t), default=float("inf"))
    shown = min(end + PASS_TAIL_S, t + APRES_PIC_S)
    corner = max((a for a in apexes if end < a <= shown + CORNER_WAIT_S), default=None)
    if corner is not None:
        shown = max(shown, corner + CORNER_EXIT_S)
    return max(t + CLIP_TAIL_S, min(shown, fault))


def story_window(m: dict, every: list[dict], apexes: list[float]) -> tuple[float, float]:
    """L'extrait de La semaine, plus long que celui de « Mes moments » (`clip_window`), où l'action doit
    arriver vite : le virage où elle se prépare, puis la voiture passée rangée derrière moi. Un
    départ, une arrivée, un incident évité : le même. Il ne commence jamais sur ma faute d'avant."""
    start, end = clip_window(m)
    earliest = max((e["end_s"] for e in every if is_fault(e) and e["end_s"] <= start), default=float("-inf"))
    if m["type"] == "battle" and m["side"]:
        return min(start, max(earliest, m["side"]["start_s"] - BUILD_LEAD_S)), end
    if m["type"] != "overtake":
        return start, end
    peak, car = peak_of(m), rival_of(m)
    start = min(start, max(earliest, peak - BUILD_LEAD_MAX_S, _duel_span(every, car, peak)[0] - BUILD_LEAD_S))
    return start, max(end, _pass_end(every, car, peak, apexes))


def _won_passes(events_doc: dict) -> list[tuple[float, int | None]]:
    """(instant, voiture) des places gagnées : un dépassement qui compte, après un vrai côte à côte
    (WON_SIDE_S au moins, dans les SIDE_BEFORE_PASS_S d'avant), et que je garde. Gardée : la voiture ne me repasse pas, même pendant ma
    faute ou mon arrêt au stand, avant un tour complet ou l'arrivée."""
    every, race = events_doc.get("events") or [], events_doc.get("race") or {}
    lap_s, finish = race.get("ref_lap_s") or 0.0, race.get("finish_s")
    seen_until = max((e["end_s"] for e in [*every, *(events_doc.get("laps") or [])] if e.get("end_s") is not None), default=0.0)
    me = (events_doc.get("player") or {}).get("car_idx")
    my_stops = [p["entry_s"] for p in events_doc.get("pit_stops") or [] if p.get("car_idx") == me and p.get("entry_s") is not None]
    sides = [e for e in every if e.get("kind") == "side_by_side"]
    won = []
    for e in every:
        if e.get("kind") != "overtake" or not e.get("counted"):
            continue
        t, car = peak_of(e), rival_of(e)
        duel = [(s["start_s"], s["end_s"]) for s in sides
                if rival_of(s) == car and s["end_s"] >= t - SIDE_BEFORE_PASS_S and s["start_s"] <= t]
        if _covered_s(duel) < WON_SIDE_S:
            continue
        repassed = [peak_of(o) for o in every if o.get("kind") == "overtaken" and rival_of(o) == car]
        back = min((b for b in [*repassed, *my_stops] if b > t), default=None)
        if (back is None and finish is not None) or (seen_until if back is None else back) - t >= lap_s:
            won.append((t, car))
    return won


def _covered_s(spans: list[tuple[float, float]]) -> float:
    """La durée couverte par ces intervalles, sans compter deux fois ceux qui se chevauchent."""
    total, end = 0.0, float("-inf")
    for a, z in sorted(spans):
        total += max(0.0, z - max(a, end))
        end = max(end, z)
    return total


def _ends_well(m: dict, every: list[dict], end: float, places: int) -> bool:
    """Faux quand un duel sans place gardée tourne mal juste après l'extrait : ma faute, ou l'adversaire qui me
    repasse. Le montrer laisserait croire à une réussite (relecture des vidéos du Red Bull Ring, 23/12)."""
    if m["type"] not in ("overtake", "battle") or places > 0:
        return True
    return not any(e["start_s"] <= end + SPOILED_S and e["end_s"] >= end if is_fault(e)
                   else e.get("kind") == "overtaken" and rival_of(e) == rival_of(m) and end < peak_of(e) <= end + SPOILED_S
                   for e in every)


def rank(events_doc: dict | None, apexes: list[float] | None = None) -> list[dict]:
    """Mes belles actions (`actions`), chacune avec ce qui la classe face aux autres (`worth`). `apexes` : les
    instants où je passe à la corde d'un virage, pour finir un dépassement au virage qui le suit.

      - `clip` : l'extrait à montrer (`story_window`), prolongé jusqu'à la dernière place gagnée quand
        elles s'enchaînent en MOMENT_LONG_S sans faute de ma part (une remontée) ;
      - `won_s` : l'instant de chaque place gagnée et gardée (`_won_passes`) dans cet extrait ;
      - `places_won` : leur nombre, moins les places que j'y perds, même reprises ; un départ n'est gardé que s'il me
        fait gagner des places, il ne compte donc jamais comme une perte ;
      - `side_by_side_s` : le temps côte à côte avec les voitures passées, ou avec l'adversaire de l'action ;
      - `ends_well` : faux pour un duel sans place gardée qui tourne mal juste après (`_ends_well`)."""
    doc = events_doc or {}
    every, passes = doc.get("events") or [], _won_passes(doc)
    times = {kind: [(peak_of(e), rival_of(e)) for e in every if e.get("kind") == kind] for kind in ("overtake", "overtaken")}
    out = []
    for m in actions(events_doc):
        start, end = story_window(m, every, apexes or [])
        fault = min((e["start_s"] for e in every if is_fault(e) and peak_of(e) > peak_of(m)), default=float("inf"))
        won = [(t, car) for t, car in passes if start <= t <= start + MOMENT_LONG_S and (t <= peak_of(m) or t < fault)]
        end = max([end, *(_pass_end(every, car, t, apexes or []) for t, car in won)])
        gained = {car for _, car in won}
        lost = {car for t, car in times["overtaken"] if start <= t <= end
                and (car in gained or not any(c == car and t < back <= end for back, c in times["overtake"]))}
        places = len(gained) - len(lost)
        rivals = gained | ({rival_of(m)} - {None})
        sides = [(e["start_s"], e["end_s"]) for e in every if e.get("kind") == "side_by_side" and rival_of(e) in rivals
                 and e["start_s"] <= end and e["end_s"] >= start]
        out.append({**m, "clip": (start, end), "won_s": sorted(t for t, _ in won),
                    "places_won": max(0, places) if m["type"] == "start" else places,
                    "side_by_side_s": round(_covered_s(sides), 1), "ends_well": _ends_well(m, every, end, places)})
    return out


def worth(m: dict) -> tuple[int, float]:
    """Ce qui classe une action de `rank` : les places gagnées, puis le temps côte à côte."""
    return m["places_won"], m["side_by_side_s"]
