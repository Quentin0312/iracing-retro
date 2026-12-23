"""Noms de moments.json (en français) pour les événements d'events.json (en anglais)."""
from __future__ import annotations

import dataclasses

from ..events import Event

# Noms de moments.json (format en français, inchangé) pour les noms anglais de la brique des
# événements : type, étiquettes, clés et valeurs des détails. Un nom absent est gardé tel quel ; un
# test vérifie qu'il n'y en a aucun.
MOMENT_TYPES = {
    "start": "depart", "overtake": "depassement_gagne", "overtaken": "depassement_perdu", "battle": "bataille",
    "mistake": "erreur", "off_track": "sortie_piste", "incident": "incident", "avoidance": "incident_evite",
    "close_finish": "arrivee", "pit_exit": "sortie_stand",
}
MOMENT_TAGS = {
    "opponent_in_trouble": "erreur_adverse", "during_my_incident": "pendant_mon_incident",
    "attack": "attaque", "defense": "defense", "probable_contact": "contact_probable", "damage": "choc_avec_degats",
    "lost_control": "perte_de_controle", "after_damage": "suite_choc", "replay_marker": "marqueur_replay",
    "last_lap": "dernier_tour", "my_stop": "mon_arret", "opponent_stop": "sortie_adversaire",
}
MOMENT_DETAILS = {
    "places_first_lap": "places_premier_tour", "duration_s": "duree_s", "min_gap_s": "ecart_min_s",
    "position_changes": "changements_de_position", "role": "role", "time_lost_s": "temps_perdu_s",
    "min_speed_pct": "vitesse_min_pct", "off_track": "hors_piste", "pace_after_pct": "rythme_apres_pct",
    "pace_before_pct": "rythme_avant_pct",
    "time_lost_after_s": "temps_perdu_ensuite_s", "damage_lap": "choc_lap", "failure_after_s": "suite_s",
    "incident_points": "points", "replay_marker": "marqueur_replay", "gap_s": "ecart_s",
    "opponent_time_lost_s": "temps_perdu_adversaire_s", "ahead": "devant", "gap_at_exit_s": "ecart_sortie_s",
    "close_s": "duree_proche_s", "exchange": "echange", "stop_s": "arret_s",
    "pit_entry_s": "entree_stand_s", "pit_exit_s": "sortie_stand_s", "places_from_stop": "places_arret",
}
MOMENT_VALUES = {"attack": "attaque", "defense": "defense", "gained": "gagne", "lost": "perdu"}
# Les types d'events.json que le montage filme. Ne le sont pas : l'incident d'une voiture proche sans
# réaction de ma part (`nearby_incident`, règle 1 : pas un incident pour moi), l'attaque et la défense
# probables d'un virage et le côte à côte, que la vidéo montre dans leur bataille.
FILMED_KINDS = frozenset(MOMENT_TYPES)
LABELS = {
    "depart": "Départ",
    "depassement_gagne": "Dépassement",
    "depassement_perdu": "Dépassement subi",
    "bataille": "Bataille",
    "incident": "Incident",
    "sortie_piste": "Sortie de piste",
    "erreur": "Erreur",
    "incident_evite": "Incident évité",
    "arrivee": "Arrivée serrée",
    "sortie_stand": "Sortie des stands",
}


def legacy(e: Event) -> Event:
    """L'événement avec les noms de moments.json (en français) : le montage et ses textes les lisent."""
    value = lambda v: MOMENT_VALUES.get(v, v) if isinstance(v, str) else v  # noqa: E731
    return dataclasses.replace(e, type=MOMENT_TYPES.get(e.type, e.type), tags=[MOMENT_TAGS.get(t, t) for t in e.tags],
                               details={MOMENT_DETAILS.get(k, k): value(v) for k, v in e.details.items()})


def pit_stop_of(st: dict) -> dict:
    """Un arrêt aux stands d'events.json avec les valeurs de moments.json (échange en français)."""
    action = st.get("exit_action")
    if action and "exchange" in action:
        action = dict(action, exchange=MOMENT_VALUES.get(action["exchange"], action["exchange"]))
    return dict(st, exit_action=action) if "exit_action" in st else dict(st)
