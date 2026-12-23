"""Vrais noms et numéros officiels des virages, par circuit et par tracé.

Le replay ne les donne pas : ils sont saisis dans `data/corner_names.json`, une
entrée par identifiant de circuit d'iRacing (un par tracé). Chaque virage y est
placé par son avancement sur le tour, pas par son numéro « Vn » : un découpage
refait ou corrigé à la main garde les bons noms.

Pour compléter un circuit : ajouter son entrée, avec ses sources ; un virage
dont le nom n'est pas sûr reste sans nom (l'appli garde alors son numéro).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

NAMES_FILE = Path(__file__).with_name("data") / "corner_names.json"
MARGIN_PCT = 0.01   # freinage et sortie : environ 40 m sur un tour de 4 km


@lru_cache(maxsize=1)
def _tracks() -> dict:
    return json.loads(NAMES_FILE.read_text(encoding="utf-8"))


def _corner_at(circuit_id: int | None, pct: float | None) -> dict | None:
    """Le virage saisi à cet avancement sur le tour (0 à 1) ; None en ligne droite,
    pour un circuit absent du fichier ou sans avancement."""
    track = _tracks().get(str(circuit_id))
    if track is None or pct is None:
        return None

    def distance(corner: dict) -> float:
        return max(corner["start_pct"] - pct, pct - corner["end_pct"], 0.0)

    closest = min(track["corners"], key=distance)
    return closest if distance(closest) <= MARGIN_PCT else None


def name_at(circuit_id: int | None, pct: float | None) -> str | None:
    """Nom du virage à cet avancement, None s'il n'en a pas. Pour un tronçon
    « Vn » du découpage, donner son apex (`apex_pct`)."""
    return (_corner_at(circuit_id, pct) or {}).get("name")


def official_number(circuit_id: int | None, pct: float | None) -> int | None:
    """Numéro officiel du virage à cet avancement, None s'il n'est pas saisi."""
    return (_corner_at(circuit_id, pct) or {}).get("number")


def corner_name(circuit_id: int | None, corner: dict) -> str:
    """Nom à afficher d'un virage du découpage : celui saisi à la main dans
    `decoupage.json`, sinon le vrai nom à son apex, sinon son identifiant « Vn »
    (l'appli n'en montre que le numéro)."""
    own = corner.get("nom")
    if own and own != corner["id"]:
        return own
    return name_at(circuit_id, corner.get("apex_pct")) or corner["id"]
