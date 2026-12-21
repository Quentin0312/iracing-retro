"""Bilan de la semaine (`semaines/<clé>/semaine.json`) : docs/format-semaine.md.

Écrit et relu par `iretro.semaine`.

Versions : 1.1 = mes erreurs, sorties de piste et incidents placés sur la carte (`mistakes`), étiquettes
de la détection et esquive sur chaque dépassement (`tags`, `avoided_incident`)."""
from __future__ import annotations

from .core import Format


def _upgrade(doc: dict) -> dict:
    doc.setdefault("mistakes", None)       # 1.0 : fautes non relevées
    for d in (doc.get("depassements") or {}).get("liste") or []:
        d.setdefault("tags", None)
        d.setdefault("avoided_incident", None)
    return doc

SEMAINE = Format(name="iretro.semaine", version="1.1", filename="semaine.json", page="format-semaine.md",
                 compact=True, upgrade=_upgrade)
