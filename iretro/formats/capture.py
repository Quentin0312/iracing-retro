"""Fichiers de la capture et du montage : docs/format-montage.md.

  courses/<course>/clips/captures.json   CLIP_CAPTURES   clips filmés à part (courses d'avant la prise
                                                         unique) : fichier et instant de début de
                                                         chaque clip ; plus écrit depuis le 22/12, lu
                                                         par le plan de montage et l'extraction
  courses/<course>/clips/plan.json       MONTAGE_PLAN    plan de montage, écrit par le plan de montage
                                                         (et `retro`), lu par le montage
  semaines/<clé>/plan.json               MONTAGE_PLAN    résumé d'une semaine (`iretro.plan_semaine`)

captures.json — versions : 1.0 = les clips directement à la racine (`{"c01": {...}}`), sans champ
« format » ; 2.0 = `{"format", "version", "clips": {"c01": {...}}}`. Un fichier 1.0 est converti en
mémoire à la lecture : les lecteurs voient toujours `doc["clips"]`.

plan.json — versions : 1.0 = `"version": 1` sans champ « format » (premiers plans, lus tels quels) ;
1.0 avec champ « format » ensuite ; 1.1 = `tours_total` sur un moment (facultatif : un plan qui réunit
plusieurs courses) ; 1.2 = `rythme` sur un bandeau (facultatif : l'approche de l'adversaire) ;
1.3 = `place_devant`, `place_derriere` sur une donnée (facultatifs). Les clés restent en français (pas de renommage hors version
majeure).
"""
from __future__ import annotations

from .core import Format

CLIP_CAPTURES_NAME = "iretro.clip-captures"


def _upgrade_captures(doc: dict) -> dict:
    if doc.get("format") == CLIP_CAPTURES_NAME and isinstance(doc.get("clips"), dict):
        return doc
    # 1.0 → 2.0 : les clips étaient à la racine du fichier
    clips = {k: v for k, v in doc.items() if k not in ("format", "version") and isinstance(v, dict)}
    doc.clear()
    doc.update({"format": CLIP_CAPTURES_NAME, "version": "1.0", "clips": clips})
    return doc


CLIP_CAPTURES = Format(name=CLIP_CAPTURES_NAME, version="2.0", filename="captures.json",
                       page="format-montage.md", legacy_unnamed=True, upgrade=_upgrade_captures)

MONTAGE_PLAN = Format(name="iretro.montage-plan", version="1.3", filename="plan.json", page="format-montage.md",
                      legacy_unnamed=True)


def clip_captures(clips_dir) -> dict:
    """Les clips filmés à part d'une course (`{id: {"fichier", "debut_s", "synchro"}}`), vide s'il n'y
    en a pas ou si le fichier est illisible."""
    doc = CLIP_CAPTURES.read(clips_dir)
    return doc["clips"] if doc else {}
