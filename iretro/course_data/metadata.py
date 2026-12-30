"""Ce qu'iRacing dit de la course : circuit, voiture, série, session, conditions, plateau."""
from __future__ import annotations

import math
import statistics

from .. import circuit as circuit_mod
from .. import compat
from ..trace import race_drivers, session_drivers
from ..values import rounded

SOF_K = 1600 / math.log(2)
# variable `Skies` du replay
SKIES = {0: "clear", 1: "partly_cloudy", 2: "mostly_cloudy", 3: "overcast"}
WET_FROM = 3    # variable `TrackWetness` : 1 sèche, 2 presque sèche, de 3 (« very lightly wet ») à 7 mouillée ; 0, pas encore connue


def _num(raw) -> float | None:
    """« 23.5 C », « 3.2 m/s », « 55 % » → nombre."""
    return compat.to_float(raw)


def sof(iratings: list[int]) -> int | None:
    """Force du plateau, formule utilisée par iRacing (moyenne exponentielle)."""
    ir = [x for x in (compat.to_float(v) for v in iratings) if x and x > 0]
    if not ir:
        return None
    return round(SOF_K * math.log(len(ir) / sum(math.exp(-x / SOF_K) for x in ir)))


def _measured(rows: list[dict]) -> dict:
    """La météo pendant ma course, lue dans le replay ; null quand il ne la donne pas. Celle que la session annonce date de son
    chargement : « 0 % » de pluie sous une averse, 33 °C pour une piste courue à 20, un vent à 5 km/h et 29° près."""
    def column(name: str) -> list[float]:
        return [v for v in (compat.to_float(r.get(name)) for r in rows) if v is not None]

    def mean(name: str, digits: int = 2, scale: float = 1.0) -> float | None:
        values = column(name)
        return rounded(scale * statistics.fmean(values), digits) if values else None

    skies = [v for v in column("Skies") if v in SKIES]
    wetness = [v for v in column("TrackWetness") if v]
    wind = [(speed, angle) for r in rows if (speed := compat.to_float(r.get("WindVel"))) is not None
            and (angle := compat.to_float(r.get("WindDir"))) is not None]
    east, north = (sum(speed * side(angle) for speed, angle in wind) for side in (math.sin, math.cos))
    return {
        "air_moyen_c": mean("AirTemp"), "piste_moyenne_c": mean("TrackTempCrew") or mean("TrackTemp"),
        "measured_wind_ms": mean("WindVel"),
        "measured_wind_from_deg": rounded(math.degrees(math.atan2(east, north)) % 360, 1) if east or north else None,
        "measured_rain_pct": mean("Precipitation", 0, 100),       # entier, comme l'annonce : trois gouttes ne s'affichent pas « 0 % »
        "wet_track_pct": rounded(100 * statistics.fmean(v >= WET_FROM for v in wetness), 1) if wetness else None,
        # le ciel qu'il a fait le plus longtemps : l'annonce dit seulement « Dynamic » quand il change
        "sky": SKIES[statistics.mode(skies)] if skies else None,
    }


def metadata(session: dict, player: int, rows: list[dict]) -> dict:
    """`rows` : les relevés du replay pendant ma course."""
    session = compat.as_dict(session)
    wk = compat.as_dict(session.get("WeekendInfo"))
    opts = compat.as_dict(wk.get("WeekendOptions"))
    drivers = session_drivers(session)
    me = drivers.get(player, {})
    race = next((s for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions"))
                 if isinstance(s, dict) and str(s.get("SessionType", "")).lower() == "race"), {})

    my_class = me.get("CarClassID")
    field = race_drivers(session).values()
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
            **_measured(rows),
        },
        "plateau": {
            # toutes classes confondues, comme les places ; la force du plateau, elle, est celle de ma classe
            "partants": len(field),
            "sof_estime": sof([d.get("IRating") for d in field if my_class is None or d.get("CarClassID") == my_class]),
            # le numéro de split et le nombre de splits viendront de l'API iRacing
            "split": None, "nb_splits": None,
        },
    }
