from iretro import weather


def test_weather_of_a_race():
    course = {"conditions": {"air_c": 18.5, "piste_c": 33.8, "air_moyen_c": 18.7, "piste_moyenne_c": 20.1,
                             "vent_ms": 5.0, "vent_direction": "5.30 rad", "pluie_pct": 0.0, "sky": "overcast"}}
    assert weather.of_course(course) == {"air_c": 18.7, "track_c": 20.1, "wind_kmh": 18.0,
                                         "wind_from_deg": 303.7, "rain_pct": 0.0, "sky": "overcast"}


def test_measured_wind_and_rain_come_first():
    announced = {"vent_ms": 5.0, "vent_direction": "5.30 rad", "pluie_pct": 0.0}
    seen = weather.of_course({"conditions": {**announced, "measured_wind_ms": 2.0, "measured_wind_from_deg": 0.0, "measured_rain_pct": 40.0}})
    assert (seen["wind_kmh"], seen["wind_from_deg"], seen["rain_pct"]) == (7.2, 0.0, 40.0)


def test_wet_race():
    assert weather.is_wet({"conditions": {"wet_track_pct": 100.0}}) and weather.is_wet({"conditions": {"wet_track_pct": 10.0}})
    for dry in ({"wet_track_pct": 1.5}, {"wet_track_pct": None}, {}, None):
        assert not weather.is_wet({"conditions": dry})


def test_start_track_temperature_is_never_shown():
    seen = weather.of_course({"conditions": {"air_c": 18.5, "piste_c": 33.8}})
    assert seen["track_c"] is None and seen["air_c"] == 18.5 and seen["sky"] is None


def test_unknown_weather():
    assert weather.of_course({}) is None
    assert weather.of_course({"conditions": {"vent_direction": "N"}}) is None
