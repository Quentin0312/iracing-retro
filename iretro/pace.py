"""Ma place si seul le rythme comptait, face à ma place à l'arrivée : ce que ma course m'a fait gagner ou perdre.

Le rythme d'un pilote est son tour médian, sans le premier tour (départ, peloton) ni les tours passés par le
stand. Le médian, et non la moyenne : une sortie de piste ne le change presque pas. Sont classés les pilotes de ma
classe qui ont au moins `MIN_LAPS` tours comptés ; au-dessous, un médian ne dit rien du rythme.
Lit `course.json` déjà chargé, bibliothèque standard seulement.
"""
from __future__ import annotations

from statistics import median

MIN_LAPS = 3


def _pace_s(car: dict) -> float | None:
    laps = [lap.get("temps_officiel_s") or lap["temps_s"] for lap in car.get("tours") or []
            if lap["n"] > 1 and not lap.get("stand") and lap.get("temps_s")]
    return median(laps) if len(laps) >= MIN_LAPS else None


def places(race: dict) -> dict:
    """`pace` : ma place au rythme ; `finish` : ma place à l'arrivée, dans ma classe quand il y en a plusieurs.
    None quand elle n'est pas connue."""
    cars = race.get("voitures") or []
    me = next((car for car in cars if car["car_idx"] == race["pilote"]["car_idx"]), None)
    if me is None:
        return {"finish": None, "pace": None}
    rivals = [car for car in cars if car.get("classe_id") == me.get("classe_id")]
    paces = [pace for car in rivals if (pace := _pace_s(car)) is not None]
    mine = _pace_s(me)
    finish = race["resultat"]["arrivee"] if len(rivals) == len(cars) else me.get("arrivee_classe_officielle")
    if finish is None and me.get("arrivee"):   # résultats d'iRacing provisoires dans le replay : l'ordre d'arrivée calculé
        finish = 1 + sum((car.get("arrivee") or 1000) < me["arrivee"] for car in rivals)
    return {"finish": finish, "pace": None if mine is None else 1 + sum(pace < mine for pace in paces)}
