"""Saison et semaine de course d'iRacing (iretro/season.py)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from iretro.formats import INDEX
from iretro.season import season_week


def _of(when):
    w = season_week(when)
    return w and (w["year"], w["season"], w["week"])


# Dates de mise à jour de https://www.iracing.com/seasons/ : la saison commence le mardi suivant.
BUILDS = {
    (2021, 2): "2021-03-09", (2021, 3): "2021-06-09", (2021, 4): "2021-09-08", (2022, 1): "2021-12-07",
    (2022, 2): "2022-03-08", (2022, 3): "2022-06-07", (2022, 4): "2022-09-07", (2023, 1): "2022-12-06",
    (2023, 2): "2023-03-07", (2023, 3): "2023-06-06", (2023, 4): "2023-09-06", (2024, 1): "2023-12-06",
    (2024, 2): "2024-03-05", (2024, 3): "2024-06-04", (2024, 4): "2024-09-04", (2025, 1): "2024-12-10",
    (2025, 2): "2025-03-11", (2025, 3): "2025-06-10", (2025, 4): "2025-09-09", (2026, 1): "2025-12-09",
    (2026, 2): "2026-03-10", (2026, 3): "2026-06-09", (2026, 4): "2026-09-09", (2027, 1): "2026-12-08",
}


@pytest.mark.parametrize("season, build", BUILDS.items())
def test_chaque_saison_commence_le_mardi_apres_sa_mise_a_jour(season, build):
    day = date.fromisoformat(build) + timedelta(days=1)
    while day.weekday() != 1:
        day += timedelta(days=1)
    assert _of(f"{day}T12:00:00+00:00") == (*season, 1)
    assert season_week(f"{day}T12:00:00+00:00")["start"] == day.isoformat()
    assert _of(f"{day - timedelta(days=1)}T12:00:00+00:00")[2] in (13, 14)


def test_les_courses_d_oulton_park_sont_en_semaine_1():
    """Le replay de ces courses dit RaceWeek 0 : la première semaine."""
    for when in ("2026-12-16T22:25:16", "2026-12-19T17:40:18", "2026-12-20T20:11:55"):
        assert season_week(when) == {"year": 2027, "season": 1, "week": 1, "start": "2026-12-15", "end": "2026-12-21"}


def test_la_semaine_change_le_mardi_a_minuit_utc():
    assert _of("2026-12-22T00:59:00+01:00") == (2027, 1, 1)
    assert _of("2026-12-22T01:00:00+01:00") == (2027, 1, 2)
    assert _of("2026-12-14T23:59:00+00:00") == (2026, 4, 13)


def test_course_partie_juste_avant_le_changement_de_semaine():
    """Partie le lundi soir (UTC), son replay est enregistré le mardi : iRacing la compte la semaine d'avant."""
    late = "2026-12-22T00:10:00+00:00"
    assert season_week(late, "6678-0")["week"] == 1
    assert season_week(late, "6678-1")["week"] == 2
    assert season_week(late, "0-0")["week"] == 2                       # hors série : RaceWeek ne dit rien
    assert season_week("2026-12-24T00:10:00+00:00", "6678-0")["week"] == 2
    assert season_week("2026-12-15T00:10:00+00:00", "6600-12")["season"] == 4


def test_semaine_supplementaire_de_2024():
    assert _of("2024-12-12T12:00:00+00:00") == (2024, 4, 14)


def test_sans_date_lisible():
    assert season_week(None) is None and season_week("hier") is None and season_week("2019-05-01T12:00:00") is None


def test_ajoutee_a_la_lecture_de_l_index():
    """Un index d'avant la 1.3 la reçoit à la lecture, sans nouvelle extraction."""
    doc = INDEX.check({"format": "iretro.index", "version": "1.2",
                       "courses": [{"id": "a", "date": "2026-12-19T17:40:18"}, {"id": "b", "date": None}]})
    assert doc["courses"][0]["season_week"]["week"] == 1 and doc["courses"][1]["season_week"] is None
