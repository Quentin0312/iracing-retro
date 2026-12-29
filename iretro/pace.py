"""Ma place si seul le rythme comptait, face à ma place à l'arrivée : ce que ma course m'a fait gagner ou perdre.

Le rythme d'un pilote est son tour médian, sans le premier tour (départ, peloton) ni les tours passés par le
stand. Le médian, et non la moyenne : une sortie de piste ne le change presque pas. Sont classés les pilotes de ma
classe qui ont au moins `MIN_LAPS` tours comptés ; au-dessous, un médian ne dit rien du rythme.

Quand la piste a été mouillée pendant ma course, un tour médian tombe entre le sec et le mouillé, et un pilote parti avant
la pluie n'a que des tours au sec : il passait devant tous ceux qui sont restés. Je me compare alors à chacun tour par tour,
sur ceux que nous avons faits tous les deux.

Lit `course.json` déjà chargé, bibliothèque standard seulement.
"""
from __future__ import annotations

from statistics import median

from .weather import is_wet

MIN_LAPS = 3


def _laps(car: dict) -> dict[int, float]:
    """Les tours comptés d'une voiture, par numéro."""
    return {lap["n"]: lap.get("temps_officiel_s") or lap["temps_s"] for lap in car.get("tours") or []
            if lap["n"] > 1 and not lap.get("stand") and lap.get("temps_s")}


def _faster(his: dict[int, float], mine: dict[int, float], lap_by_lap: bool) -> bool:
    if lap_by_lap:
        ratios = [his[n] / mine[n] for n in his.keys() & mine.keys()]
        return len(ratios) >= MIN_LAPS and median(ratios) < 1
    return len(his) >= MIN_LAPS and median(his.values()) < median(mine.values())


def places(race: dict) -> dict:
    """`pace` : ma place au rythme ; `finish` : ma place à l'arrivée, dans ma classe quand il y en a plusieurs.
    None quand elle n'est pas connue."""
    cars = race.get("voitures") or []
    me = next((car for car in cars if car["car_idx"] == race["pilote"]["car_idx"]), None)
    if me is None:
        return {"finish": None, "pace": None}
    rivals = [car for car in cars if car.get("classe_id") == me.get("classe_id")]
    mine, wet = _laps(me), is_wet(race)
    finish = race["resultat"]["arrivee"] if len(rivals) == len(cars) else me.get("arrivee_classe_officielle")
    if finish is None and me.get("arrivee"):   # résultats d'iRacing provisoires dans le replay : l'ordre d'arrivée calculé
        finish = 1 + sum((car.get("arrivee") or 1000) < me["arrivee"] for car in rivals)
    pace = 1 + sum(_faster(_laps(car), mine, wet) for car in rivals) if len(mine) >= MIN_LAPS else None
    return {"finish": finish, "pace": pace}
