"""Saison et semaine de course d'iRacing d'une date : seul endroit qui les calcule.

iRacing découpe l'année en quatre saisons (« 2027 Season 1 » commence en décembre 2026). Une saison
dure 13 semaines : 12 de championnat, puis la semaine 13, sans championnat. Une semaine va du mardi
0 h UTC au lundi. Quand le calendrier dérive, une saison en compte une de plus (`LONG_SEASONS`).

Le replay donne le numéro de la semaine (`WeekendInfo.RaceWeek`, compté à partir de 0) mais jamais
le nom de la saison : son `SeasonID` est propre à chaque série. Le calendrier donne les deux, et la
même semaine pour toutes les séries, courses hors série comprises. Il a été vérifié le 22/12/2026 :
  - sur les 24 saisons de https://www.iracing.com/seasons/ (2021 à 2027), qui commencent toutes le
    mardi suivant la mise à jour de la saison ;
  - sur les replays de l'utilisateur (RaceWeek 0 les 16, 19 et 20/12/2026 : semaine 1).

Bibliothèque standard seulement : tourne sous Windows et Linux.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

FIRST_SEASON = (2021, 1)
FIRST_START = date(2020, 12, 15)       # mardi de la semaine 1 de FIRST_SEASON
SEASON_WEEKS = 13
# Saisons à rallonge, à compléter quand iRacing en annonce une.
# 2024 S4 : https://www.iracing.com/2024-season-4s-extra-week-how-does-it-work/
LONG_SEASONS = {(2024, 4): 14}


def season_week(when: str | None, week_key: str | None = None) -> dict | None:
    """La semaine de course d'une date ISO (`course.json` : heure du PC, sans fuseau) :
    {"year", "season", "week" (à partir de 1), "start" (mardi), "end" (lundi)}.
    None si la date manque, ne se lit pas ou précède le calendrier connu.

    `week_key` : `cles.week_end` de la course (« SeasonID-RaceWeek »). La date d'une course est celle
    où son replay a été enregistré, donc sa fin : partie le lundi à 23 h 45 UTC, elle finit le mardi.
    Dans les 24 h qui suivent le changement, elle reste à la semaine d'avant si iRacing le dit."""
    found = _calendar_week(when)
    raced = _race_week(week_key)
    if found and raced is not None and raced != found["week"] - 1:
        before = _calendar_week(when, timedelta(days=1))
        if before and before["week"] - 1 == raced:
            return before
    return found


def _race_week(week_key: str | None) -> int | None:
    """RaceWeek, seulement pour une course de série : hors série (SeasonID 0), il vaut toujours 0."""
    season_id, _, week = str(week_key or "").partition("-")
    return int(week) if season_id.isdigit() and int(season_id) and week.isdigit() else None


def _calendar_week(when: str | None, earlier: timedelta = timedelta(0)) -> dict | None:
    try:
        day = (datetime.fromisoformat(when).astimezone(timezone.utc) - earlier).date()
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    (year, season), start = FIRST_SEASON, FIRST_START
    if day < start:
        return None
    while True:
        weeks = LONG_SEASONS.get((year, season), SEASON_WEEKS)
        following = start + timedelta(weeks=weeks)
        if day < following:
            break
        start = following
        year, season = (year, season + 1) if season < 4 else (year + 1, 1)
    n = (day - start).days // 7
    first = start + timedelta(weeks=n)
    return {"year": year, "season": season, "week": n + 1,
            "start": first.isoformat(), "end": (first + timedelta(days=6)).isoformat()}
