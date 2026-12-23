"""Arrêt demandé par le bouton Arrêter de la page Analyses."""
from __future__ import annotations

from pathlib import Path

from .. import batch_state
from . import paths


class Arrete(Exception):
    """Quentin a demandé l'arrêt de l'analyse : la course est remise comme avant, le lot s'arrête."""


def fichier_arret() -> Path:
    """Posé par la page Analyses (iretro.analyses_actions.stop), lu par le lot entre deux secondes."""
    return batch_state.stop_file(paths.dossier_lot())


def arret_demande() -> bool:
    return fichier_arret().exists()
