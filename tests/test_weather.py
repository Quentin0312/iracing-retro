from iretro import weather


def test_weather_of_a_race():
    course = {"conditions": {"air_c": 18.5, "piste_c": 33.8, "air_moyen_c": 18.7, "piste_moyenne_c": 20.1,
                             "vent_ms": 5.0, "vent_direction": "5.30 rad", "pluie_pct": 0.0, "sky": "overcast"}}
    assert weather.of_course(course) == {"air_c": 18.7, "track_c": 20.1, "wind_kmh": 18.0,
                                         "wind_from_deg": 303.7, "rain_pct": 0.0, "sky": "overcast"}


def test_start_track_temperature_is_never_shown():
    seen = weather.of_course({"conditions": {"air_c": 18.5, "piste_c": 33.8}})
    assert seen["track_c"] is None and seen["air_c"] == 18.5 and seen["sky"] is None


def test_unknown_weather():
    assert weather.of_course({}) is None
    assert weather.of_course({"conditions": {"vent_direction": "N"}}) is None
