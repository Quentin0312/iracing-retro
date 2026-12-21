"""Fichiers du lot de nuit : docs/format-lot-etat.md.

  lot/etat.json                 BATCH_STATE      où en est chaque replay (écrit par le lot, lu par la
                                                 page Analyses par `iretro.batch_state`)
  courses/<course>/replay.json  REPLAY_ARCHIVE   la copie archivée du replay (taille, empreinte),
                                                 écrite par le lot, lue par l'extraction

Versions : 1.0 = `"version": 1` sans champ « format » (premiers fichiers, lus tels quels) ; 1.0 avec
champ « format » ensuite. Les clés d'origine restent en français (pas de renommage hors version
majeure).
"""
from __future__ import annotations

from .core import Format


def _upgrade_state(doc: dict) -> dict:
    doc.setdefault("dernier_lot", None)
    if not isinstance(doc.get("replays"), dict):
        doc["replays"] = {}
    return doc


BATCH_STATE = Format(name="iretro.batch-state", version="1.0", filename="etat.json", page="format-lot-etat.md",
                     legacy_unnamed=True, upgrade=_upgrade_state)

REPLAY_ARCHIVE = Format(name="iretro.replay-archive", version="1.0", filename="replay.json",
                        page="format-lot-etat.md", legacy_unnamed=True)
