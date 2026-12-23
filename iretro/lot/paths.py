"""Dossiers du lot (iRacingRetro/lot, courses, replays archivés) et place libre sur le disque."""
from __future__ import annotations

import shutil
from pathlib import Path

from ..common import DATA_DIR


def dossier_lot() -> Path:
    d = DATA_DIR / "lot"
    d.mkdir(parents=True, exist_ok=True)
    return d


def dossier_course(nom: str) -> Path:
    return DATA_DIR / "courses" / Path(nom).stem


def dossier_archives() -> Path:
    return DATA_DIR / "replays"


def espace_libre_go() -> float:
    return shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else DATA_DIR.parent).free / 1e9
