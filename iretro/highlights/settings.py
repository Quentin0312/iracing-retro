"""Réglages du montage : durée des clips et choix des caméras, en plus de ceux de la détection."""
from __future__ import annotations

from dataclasses import dataclass

from ..events import Settings as DetectionSettings


@dataclass
class Settings(DetectionSettings):
    """Réglages de la détection (iretro.events) et, en plus, ceux du montage : clips et caméras."""
    long_battle_s: float = 30.0      # au-delà, on ne garde que les passages les plus serrés
    clip_merge_gap_s: float = 2.0
    # Caméra selon l'écart réel avec mes voisins (décision du 20/12/2026, retour sur la vidéo d'Oulton Park 5)
    cam_back_s: float = 0.5          # voiture à moins de 0,5 s derrière : Chase reculée…
    cam_back_release_s: float = 0.7  # … gardée tant qu'elle reste à moins de 0,7 s (pas de va-et-vient)
    cam_side_s: float = 0.1          # voiture devant à moins de 0,1 s : côte à côte, Chase reculée
    cam_lead_s: float = 1.0          # on passe sur la caméra plus large 1 s avant, pour voir arriver
    cam_min_shot_s: float = 3.0      # plan le plus court : une coupe trop rapide rend mal
    contact_hold_s: float = 3.0      # contact : Chase reculée jusqu'à 3 s après, même si une faute mieux notée suit
