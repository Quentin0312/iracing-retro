"""Virages de chaque circuit, livrés avec l'appli : leur place sur le tour, leur numéro et leur vrai nom.

Le replay ne les donne pas : ils sont saisis dans `data/corner_names.json`, une entrée par identifiant de
circuit d'iRacing (un par tracé). Chaque virage y est placé par son avancement sur le tour :

- `id` : ce virage est un tronçon du découpage (`perf.decoupage`), sous cet identifiant (« V9 », son numéro
  officiel ; quelques lettres quand il n'en a pas). Sans `id` : pris à fond, ou enchaîné avec le tronçon voisin ;
- `name` : son vrai nom, seulement s'il est vérifié sur deux sources. Sinon l'appli montre son numéro ;
- `turn` : `R` (à droite) ou `L` (à gauche), pour vérifier que le tracé est bien celui-là ; absent d'une chicane ;
- `from_pct`, `apex_pct` : début du tronçon et apex déjà mesurés sur une vraie course, repris tels quels.

Pour compléter un circuit : docs/format-analyse.md, « Découpage en virages ».
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

NAMES_FILE = Path(__file__).with_name("data") / "corner_names.json"
MARGIN_PCT = 0.01   # freinage, apex et sortie : environ 40 m sur un tour de 4 km


@lru_cache(maxsize=1)
def _tracks() -> dict:
    return json.loads(NAMES_FILE.read_text(encoding="utf-8"))


def corners(circuit_id: int | None) -> list[dict]:
    """Les virages livrés d'un circuit, dans l'ordre du tour ; vide si le circuit n'est pas saisi."""
    return _tracks().get(str(circuit_id), {}).get("corners", [])


def closest(corners: list[dict], pct: float) -> dict | None:
    """Le virage livré à cet avancement (0 à 1), ou le plus proche à `MARGIN_PCT` près ; None en ligne droite."""
    def distance(corner: dict) -> float:
        return max(corner["start_pct"] - pct, pct - corner["end_pct"], 0.0)

    found = min(corners, key=distance, default=None)
    return found if found and distance(found) <= MARGIN_PCT else None


def name_at(circuit_id: int | None, pct: float | None) -> str | None:
    """Nom du virage à cet avancement, None s'il n'en a pas, en ligne droite ou hors des circuits saisis.
    Pour un tronçon « Vn » du découpage, donner son apex (`apex_pct`)."""
    return None if pct is None else (closest(corners(circuit_id), pct) or {}).get("name")


def corner_name(circuit_id: int | None, corner: dict) -> str:
    """Nom à afficher d'un virage du découpage : celui de `decoupage.json` (livré avec l'appli ou saisi à la
    main), sinon le vrai nom à son apex, sinon son identifiant « Vn » (l'appli n'en montre que le numéro)."""
    own = corner.get("nom", corner["id"])
    if own != corner["id"]:
        return own or corner["id"]   # null : aucun nom sûr pour ce virage, ne pas en chercher
    return name_at(circuit_id, corner.get("apex_pct")) or corner["id"]
