"""Seuils de la détection des événements de ma course : un seul endroit, écrit dans l'objet `settings`
d'events.json et décrit dans le tableau des événements détectés (CLAUDE.md, Références)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..stands import StandSettings
from ..track_state import TRACK_CHANGE


@dataclass
class Settings:
    confirm_pass_s: float = 2.0      # un dépassement doit tenir au moins ce temps
    pass_max_gap_s: float = 3.0      # écart max autour du croisement pour un vrai dépassement
    pit_margin_s: float = 5.0        # 5 s avant d'entrer dans la voie des stands et après en être sorti : ni dépassement, ni faute, ni réaction
    battle_gap_s: float = 1.0        # écart max pour parler de bataille
    battle_min_s: float = 10.0       # durée min d'une bataille
    battle_tolerance_s: float = 3.0  # trou toléré dans une bataille (écart > seuil brièvement)
    battle_join_s: float = 10.0      # deux batailles face au même pilote n'en font qu'une si l'écart ne dépasse jamais le seuil plus de 10 s d'affilée
    close_gap_s: float = 0.35        # « roue dans roue »
    slow_ratio: float = 0.6          # vitesse < 60 % de la normale = ralentissement anormal
    slow_min_s: float = 0.8
    offtrack_min_s: float = 0.3
    incident_merge_s: float = 3.0
    contact_length_m: float = 4.0    # contact probable : l'autre voiture à moins d'une longueur (4 m) de moi…
    contact_pass_s: float = 0.5      # … et pas seulement croisée : à cette vitesse relative, le chevauchement dure 0,5 s
    contact_points: int = 3          # télémétrie : le compteur d'iRacing monte d'au moins 3 points = contact fort…
    loss_points: int = 2             # … ou deux fois de suite de 2 : la perte de contrôle, puis le choc fort (4) qui la remplace…
    shock_lookback_s: float = 1.5    # … dont le choc est la plus forte secousse de la 1,5 s d'avant
    marker_repeat_s: float = 6.0     # marqueur du replay à moins de 6 s du précédent de la même voiture : répétition
    onset_ratio: float = 0.9         # la perte de contrôle commence quand ma vitesse passe sous 90 % de la normale…
    onset_lookback_s: float = 4.0    # … au plus 4 s avant le ralentissement franc
    spin_ratio: float = 0.25         # vitesse tombée sous 25 % = tête-à-queue ou arrêt (perte de contrôle)
    avoided_max_gap_s: float = 3.0   # incident d'une voiture jusqu'à 3 s devant moi
    in_trouble_lost_s: float = 2.0   # voiture en perdition (incident évité, voiture en difficulté) : 2 s perdues…
    in_trouble_ratio: float = 0.3    # … ou vitesse tombée sous 30 % de son habitude (même seuil, décision du 21/12)
    close_finish_s: float = 1.0
    last_lap_bonus: int = 15
    approach_extra_s: float = 12.0   # un dépassement subi ou une défense commence au plus 12 s plus tôt…
    approach_gap_s: float = 1.5      # … dès que la voiture revient à moins de 1,5 s, pour voir l'approche (et mon erreur)
    damage_window_s: float = 20.0    # rythme mesuré pendant 20 s après un incident (sur autant de route, piste mouillée)…
    damage_ratio: float = 0.93       # … sous 93 % de la normale = voiture abîmée (choc avec dégâts)
    pace_before_s: float = 10.0      # rythme mesuré pendant les 10 s avant une faute : la référence des dégâts
    # Ma réaction à l'incident d'une autre voiture (règle 1, conception du 20/12) : à régler sur de vraies courses
    reaction_window_s: float = 4.0   # mesurée jusqu'à 4 s après être arrivé là où l'autre a perdu le contrôle, et jusqu'à le passer
    reaction_cost_s: float = 0.2     # réaction si j'y perds au moins 0,2 s face à mes autres tours…
    reaction_speed_drop: float = 0.1  # … ou si ma vitesse mini y tombe 10 points sous mon habitude
    reaction_steer_deg: float = 15.0  # télémétrie : coup de volant de plus de 15° hors de mon habitude…
    reaction_brake: float = 0.3      # … ou 30 % de frein en plus de mon habitude…
    reaction_telemetry_laps: int = 5  # … prise dans au moins 5 autres tours
    recovery_max_s: float = 10.0     # retour à un rythme normal (fin d'un incident) cherché au plus 10 s après
    pace_s: float = 1.0              # rythme pris ou retrouvé : au moins onset_ratio de la vitesse habituelle pendant 1 s
    pace_max_s: float = 20.0         # au départ : fautes cherchées dès le rythme pris, au plus tard 20 s après le départ
    side_by_side_m: float = 4.0      # côte à côte : ma voisine directe à moins d'une longueur (4 m en piste)…
    side_by_side_min_s: float = 0.5  # … pendant au moins 0,5 s…
    side_by_side_min_kmh: float = 40.0  # … quand je roule (pas deux voitures arrêtées ou au pas après un accrochage)
    clear_air_gap_s: float = 1.0     # tour à l'air libre : aucune voiture à moins de 1 s (décision du 20/12)
    pressure_gap_s: float = 1.0      # je mets la pression / je suis sous pression : voisine directe à moins de 1 s…
    pressure_share: float = 0.5      # … pendant au moins la moitié du tour (le tour porte la bande)
    contested_gap_s: float = 0.5     # attaque ou défense probable : voisine directe à moins de 0,5 s dans le virage…
    contested_loss_s: float = 0.1    # … et au moins 0,1 s perdue face à mon temps médian dans ce virage
    missed_corner_loss_s: float = 0.7  # erreur : au moins 0,7 s perdue face à mon temps médian dans un virage…
    missed_corner_gap_s: float = 1.0   # … sans aucune voiture à moins de 1 s…
    missed_corner_calm_s: float = 5.0  # … ni faute, incident évité, virage raté ou arrêt au stand dans les 5 s d'avant (j'arrive encore lent)
    track_change: float = TRACK_CHANGE  # la piste change (pluie, piste qui sèche) : le rythme du peloton bouge de plus de 4 % entre deux moments de la course
    stands: StandSettings = field(default_factory=StandSettings)  # arrêts et action en sortie (iretro/stands.py)
