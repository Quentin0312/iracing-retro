"""Mes dépassements et mes fautes de la semaine, placés sur la carte, d'après les événements de chaque
course (`events.json`, seule source : rien n'est détecté ici)."""
from __future__ import annotations

from ..circuit import position_on_map
from ..formats.events import shown_events
from ..values import rounded
from .donnees import CourseSemaine
from .videos import videos_moment

TYPES_DEPASSEMENT = {"overtake": True, "overtaken": False}   # types d'events.json
FAUTES = ("mistake", "off_track", "incident")                # mes fautes (events.json)


def _localiser(c: CourseSemaine, ok: set[str], t: float, virages: list[dict]) -> tuple[str | None, float | None]:
    """Virage et avancement sur le tour où était ma voiture à l'instant t."""
    if c.id not in ok:
        return None, None
    bornes = {v["id"]: (v["debut_pct"], v["fin_pct"]) for v in virages}
    for p in c.analyse.get("passages") or []:
        a, b = p.get("debut_s"), p.get("fin_s")
        if a is not None and b is not None and a <= t < b and p["virage"] in bornes:
            d, f = bornes[p["virage"]]
            return p["virage"], rounded(d + (t - a) / (b - a) * (f - d), 4)
    return None, None


def _placer(c: CourseSemaine, ok: set[str], t: float, virages: list[dict],
            plan: dict | None) -> tuple[str | None, float | None, dict | None]:
    """Virage, avancement et point de la carte (x, y) où était ma voiture à l'instant t. Une course sans tracé à
    elle se place sur celui de la semaine (`plan`) : c'est le même circuit."""
    virage, pct = _localiser(c, ok, t, virages)
    circuit = c.circuit or plan
    if circuit is None or pct is None:
        return virage, pct, None
    x, y = position_on_map(circuit, pct)
    return virage, pct, {"x": round(x, 1), "y": round(y, 1)}


def _pic(mo: dict) -> float | None:
    return mo.get("peak_s") if mo.get("peak_s") is not None else mo.get("start_s")


def _esquive(e: dict, par_id: dict[str, dict]) -> bool:
    """Je passe une voiture dont j'ai évité l'incident : mon dépassement est la conséquence d'un
    incident évité, ou j'ai réagi à sa perte de contrôle sans la toucher, ou ma réaction n'a pas pu
    être mesurée (events.json, règles 1 et 2, écart N°20 ; avec un contact, c'est mon incident)."""
    if e.get("kind") != "overtake":
        return False
    cause = par_id.get(e.get("part_of") or "")
    return (cause is not None and cause.get("kind") == "avoidance") \
        or (e.get("counted") is False and e.get("my_reaction") in ("reaction", None))


def zones_de_depassement(courses: list[CourseSemaine], ok: set[str], virages: list[dict], plan: dict | None = None) -> dict:
    """Là où j'ai dépassé et été dépassé, placé sur la carte (virage et point du tour), d'après les
    événements de chaque course (`events.json`), seule source : rien n'est détecté ici.

    Chaque dépassement garde ce qu'en dit la brique des événements : `part_of` (l'événement dont il
    est la conséquence : mon incident, l'incident que j'évite), `counted` (compte-t-il comme un
    dépassement), `my_reaction`, `tags`, et `avoided_incident` : je double une voiture dont j'ai
    évité l'incident. Les totaux ne comptent que les dépassements qui comptent (`counted`)."""
    liste = []
    for c in courses:
        evenements = shown_events(c.evenements)
        par_id = {e["id"]: e for e in evenements}
        esquives_ratees = {e["part_of"] for e in evenements if e.get("kind") in FAUTES
                           and par_id.get(e["part_of"] or "", {}).get("kind") == "avoidance"}
        clips = [k for k in c.manifeste.get("clips") or [] if k.get("debut_s") is not None and k.get("fin_s") is not None]
        for e in evenements:
            if e.get("kind") not in TYPES_DEPASSEMENT:
                continue
            pic = _pic(e)
            virage, pct, carte = _placer(c, ok, pic, virages, plan)
            # ma sortie de piste pendant l'esquive n'est pas montrée seule : ses places perdues se lisent ici
            cause = par_id.get(e["part_of"] or "")
            places = cause if cause is not None and cause["id"] in esquives_ratees else e
            liste.append({
                "id": f"{c.id}/{e['id']}", "course": c.id, "date": c.date, "gagne": TYPES_DEPASSEMENT[e["kind"]],
                "tour": e.get("lap"), "t_s": pic, "virage": virage, "pct": pct, "carte": carte,
                "adversaire": (e.get("opponent") or {}).get("name"), "position_avant": places.get("position_before"),
                "position_apres": places.get("position_after"), "score": e.get("score"),
                "retenu": any(k["debut_s"] <= pic <= k["fin_s"] for k in clips) if pic is not None else False,
                "tags": list(e.get("tags") or []), "part_of": e["part_of"], "counted": e.get("counted"),
                "my_reaction": e.get("my_reaction"), "avoided_incident": _esquive(e, par_id),
                "videos": videos_moment(c.manifeste, e.get("start_s", pic), e.get("end_s", pic), pic)})
    compte = [d for d in liste if d["counted"] is not False]
    par_virage = []
    for v in virages:
        g = sum(1 for d in compte if d["virage"] == v["id"] and d["gagne"])
        p = sum(1 for d in compte if d["virage"] == v["id"] and not d["gagne"])
        par_virage.append({"virage": v["id"], "gagnes": g, "perdus": p})
    return {"gagnes": sum(d["gagne"] for d in compte), "perdus": sum(not d["gagne"] for d in compte),
            "non_places": sum(d["virage"] is None for d in liste), "virages": par_virage, "liste": liste}


def mes_erreurs(courses: list[CourseSemaine], ok: set[str], virages: list[dict], plan: dict | None = None) -> dict:
    """Mes erreurs, sorties de piste et incidents de la semaine (`events.json`, vocabulaire du 20/12),
    placés sur la carte là où ma voiture était quand j'ai perdu le contrôle. Les champs reprennent
    ceux des moments de Une course (`kind`, `part_of`, places avant et après conséquences comprises),
    pour que l'appli les dise de la même façon."""
    out = []
    for c in courses:
        evenements = shown_events(c.evenements)
        # un incident évité sans dépasser n'est pas sur la carte : ma sortie de piste qui en vient s'y montre seule
        absents = {e["id"] for e in evenements if e.get("kind") == "avoidance"} \
            - {e["part_of"] for e in evenements if e.get("kind") == "overtake"}
        for e in evenements:
            if e.get("kind") not in FAUTES or e.get("start_s") is None:
                continue
            pic = _pic(e)
            corner, progress, xy = _placer(c, ok, pic, virages, plan)
            out.append({
                "id": f"{c.id}/{e['id']}", "race": c.id, "date": c.date, "kind": e["kind"], "lap": e.get("lap"),
                "start_s": e.get("start_s"), "end_s": e.get("end_s"), "peak_s": pic,
                "corner": corner, "progress": progress, "map": xy,
                "opponent": (e.get("opponent") or {}).get("name"), "tags": list(e.get("tags") or []),
                "position_before": e.get("position_before"), "position_after": e.get("position_after"),
                "part_of": f"{c.id}/{e['part_of']}" if e["part_of"] and e["part_of"] not in absents else None,
                "time_lost_s": e.get("time_lost_s"),
                "videos": videos_moment(c.manifeste, e["start_s"], e.get("end_s", pic), pic)})
    return {"list": out}
