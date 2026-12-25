"""Ce qu'iRacing dit de la course : circuit, voiture, série, session, conditions, plateau."""
from __future__ import annotations

import math
import statistics

from .. import circuit as circuit_mod
from .. import compat
from ..trace import session_drivers
from ..values import rounded

SOF_K = 1600 / math.log(2)
# variable `Skies` du replay
SKIES = {0: "clear", 1: "partly_cloudy", 2: "mostly_cloudy", 3: "overcast"}


def _num(raw) -> float | None:
    """« 23.5 C », « 3.2 m/s », « 55 % » → nombre."""
    return compat.to_float(raw)


def sof(iratings: list[int]) -> int | None:
    """Force du plateau, formule utilisée par iRacing (moyenne exponentielle)."""
    ir = [x for x in (compat.to_float(v) for v in iratings) if x and x > 0]
    if not ir:
        return None
    return round(SOF_K * math.log(len(ir) / sum(math.exp(-x / SOF_K) for x in ir)))


def metadata(session: dict, player: int, rows: list[dict]) -> dict:
    session = compat.as_dict(session)
    wk = compat.as_dict(session.get("WeekendInfo"))
    opts = compat.as_dict(wk.get("WeekendOptions"))
    drivers = session_drivers(session)
    me = drivers.get(player, {})
    race = next((s for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions"))
                 if isinstance(s, dict) and str(s.get("SessionType", "")).lower() == "race"), {})

    def mean_of(var):
        vals = [v for v in (compat.to_float(r.get(var)) for r in rows) if v is not None]
        return rounded(statistics.fmean(vals), 2) if vals else None

    skies = [v for v in (compat.to_float(r.get("Skies")) for r in rows) if v in SKIES]

    my_class = me.get("CarClassID")
    field = [d for d in drivers.values() if not d.get("CarIsPaceCar") and not d.get("IsSpectator")
             and (my_class is None or d.get("CarClassID") == my_class)]
    laps_planned = race.get("SessionLaps")
    return {
        "circuit": {
            "id": wk.get("TrackID"), "nom": wk.get("TrackName"), "nom_affiche": wk.get("TrackDisplayName"),
            "configuration": wk.get("TrackConfigName"),
            "longueur_m": rounded(circuit_mod.track_length_m(wk), 1),
            "ville": wk.get("TrackCity"), "pays": wk.get("TrackCountry"),
            "virages": wk.get("TrackNumTurns"),
        },
        "voiture": {
            "id": me.get("CarID"), "nom": me.get("CarScreenName"), "nom_court": me.get("CarScreenNameShort"),
            "chemin": me.get("CarPath"), "classe_id": my_class, "classe": me.get("CarClassShortName"),
        },
        "serie": {
            "id": wk.get("SeriesID"), "saison_id": wk.get("SeasonID"), "semaine": wk.get("RaceWeek"),
            "ligue_id": wk.get("LeagueID") or None, "officielle": wk.get("Official"),
            "categorie": wk.get("Category"), "type_evenement": wk.get("EventType"),
        },
        "session": {
            "session_id": wk.get("SessionID"), "subsession_id": wk.get("SubSessionID"),
            "num_session_course": race.get("SessionNum"),
            "tours_prevus": laps_planned if isinstance(laps_planned, int) else None,
            "duree_prevue": race.get("SessionTime"),
            "depart": opts.get("StandingStart") and "arrêté" or ("lancé" if opts else None),
            "version_simulateur": wk.get("BuildVersion"),
        },
        "en_jeu": {"date": opts.get("Date"), "heure": opts.get("TimeOfDay")},
        "conditions": {
            "air_c": _num(wk.get("TrackAirTemp")), "piste_c": _num(wk.get("TrackSurfaceTemp")),
            "ciel": wk.get("TrackSkies"), "meteo": wk.get("TrackWeatherType"),
            "vent_ms": _num(wk.get("TrackWindVel")), "vent_direction": wk.get("TrackWindDir"),
            "humidite_pct": _num(wk.get("TrackRelativeHumidity")), "brouillard_pct": _num(wk.get("TrackFogLevel")),
            "pluie_pct": _num(wk.get("TrackPrecipitation")),
            # moyennes sur la course, lues dans le replay quand le simulateur les donne
            "air_moyen_c": mean_of("AirTemp"), "piste_moyenne_c": mean_of("TrackTempCrew") or mean_of("TrackTemp"),
            # le ciel qu'il a fait le plus longtemps : l'annonce dit seulement « Dynamic » quand il change
            "sky": SKIES[statistics.mode(skies)] if skies else None,
        },
        "plateau": {
            "partants": len(field),
            "sof_estime": sof([d.get("IRating") for d in field]),
            # le numéro de split et le nombre de splits viendront de l'API iRacing
            "split": None, "nb_splits": None,
        },
    }
