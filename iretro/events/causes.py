"""Qui a causé quoi (règle 2) : une place gagnée ou perdue à cause d'un incident en est la
conséquence, pas un dépassement."""
from __future__ import annotations

from . import reaction
from .event import Event
from .verdict import MY_FAULTS

DODGE_S = 4.0   # comme les places échangées autour d'un incident (`link_causes`)


def contact_confirmed(m: Event) -> bool:
    """Mon contact probable tient : vu dans le replay, et pas contredit par le verdict d'iRacing de
    son tour quand il existe (prioritaire : sans contact voiture noté, pas de contact)."""
    noted = m.evidence.get("iracing_events")
    return "probable_contact" in m.tags and (noted is None or "car_contact" in noted or "incident_points" in m.evidence)


def _from(m: Event) -> float:
    """Début de ce que mon incident peut causer : 1 s avant ma perte de contrôle, repérée après coup dans
    le replay ; l'instant même d'un choc mesuré par la télémétrie."""
    return m.incident_window[0] - (0.0 if m.bare_shock else 1.0)


def link_causes(events: list[Event]) -> None:
    """Règle 2 : un changement de place causé par un incident n'est pas un dépassement, c'est sa
    conséquence. Une seule fenêtre, de la perte de contrôle au retour à un rythme normal :
    - je suis passé pendant mon erreur, ma sortie ou mon incident : causé par elle ; pendant que
      j'évite l'incident d'une autre voiture (réaction, ou réaction inconnue, écart N°20) : causé
      par l'incident évité ;
    - je passe la voiture que j'ai touchée : causé par mon contact, la place gagnée en fait partie
      (écart N°17) ;
    - je passe une voiture pendant son incident : causé par l'événement de son incident, quand il
      existe (incident évité ou incident proche) ;
    - un incident qui suit un choc avec dégâts est causé par ce choc (étiquette « after_damage »).
    Puis, pour chaque dépassement fait ou subi, s'il compte comme tel (`counted`)."""
    # mes fautes, et l'incident d'un autre où je l'ai touché (le contact en fait mon incident, règle 1)
    mine = [e for e in events if e.incident_window and (e.type in MY_FAULTS or (
        e.type == "avoidance" and e.my_reaction == reaction.CONTACT))]
    others = [e for e in events if e.type == "avoidance" and e.incident_window]
    for e in events:
        if e.type == "overtaken":
            e.caused_by = next((m for m in mine if _from(m) <= e.peak_s <= m.incident_window[1]), None)
            if e.caused_by is None:   # je lève ou je freine pour éviter un incident, une voiture me passe
                e.caused_by = next((m for m in others if m.my_reaction in (reaction.REACTION, None)
                                    and m.opponent != e.opponent
                                    and m.incident_window[0] - 1.0 <= e.peak_s <= m.incident_window[1] + 4.0), None)
        elif e.type == "overtake":
            # je la passe après l'avoir touchée : la place fait partie de mon contact, pas d'esquive
            e.caused_by = next((m for m in mine if m.opponent == e.opponent
                                and (contact_confirmed(m) or m.my_reaction == reaction.CONTACT)
                                and _from(m) <= e.peak_s <= m.incident_window[1] + 4.0), None)
            if e.caused_by is not None:
                e.my_reaction, e.cost_s = reaction.CONTACT, None
                e.evidence, e.sources = dict(e.caused_by.evidence), list(e.caused_by.sources)
                continue
            if not e.incident_window:
                continue
            e.caused_by = next((m for m in others if m.opponent == e.opponent
                                and m.incident_window[0] - 1.0 <= e.peak_s <= m.incident_window[1] + 4.0), None)
            if e.caused_by is not None:  # une seule mesure de ma réaction pour la scène : celle de son incident
                e.my_reaction, e.cost_s = e.caused_by.my_reaction, e.caused_by.cost_s
                e.evidence, e.sources = dict(e.caused_by.evidence), list(e.caused_by.sources)
    faults = [e for e in mine if e.type in MY_FAULTS]
    for prev, m in zip(faults, faults[1:]):
        if "after_damage" in m.tags and "damage" in prev.tags:
            m.caused_by = prev
    # Ce qui compte comme dépassement (« mes dépassements », « dépassé ») : ni une place perdue pendant
    # mon incident, ni une place gagnée sur une voiture déjà en perdition avant que je la passe, avec
    # ou sans réaction de ma part (décision de Quentin du 20/12 : sans réaction, ce n'est pas un
    # dépassement comme les autres ; la page qui le montre le dit en gris, avec le même symbole),
    # ni une place gagnée en la touchant. Sans événement cause (incident trop loin pour un incident
    # évité), le dépassement porte lui-même ma réaction. Une seule fenêtre autour de ma faute, celle
    # de `caused_by` (décision du 21/12, écart N°15).
    for e in events:
        if e.type == "overtaken":
            e.counted = e.caused_by is None
        elif e.type == "overtake":
            e.counted = e.caused_by is None and e.incident_window is None


def dodged(e: Event) -> bool:
    """L'incident d'une autre voiture que j'évite en réagissant : incident évité, ou voiture en perdition que je passe."""
    return e.type in ("avoidance", "overtake") and e.incident_window is not None and e.my_reaction == reaction.REACTION


def link_dodges(events: list[Event]) -> None:
    """Une sortie de piste ou une erreur faite pour éviter l'incident d'une autre voiture fait partie de cet
    évitement (demande de Quentin du 25/12) : une seule action, un seul événement montré. Elle commence après la
    perte de contrôle de l'autre, à DODGE_S au plus de l'instant où je la passe (à défaut, de celui où j'arrive là
    où elle l'a perdu) : partir seul dans un autre virage, bien avant d'arriver sur elle, reste ma faute. Un contact
    ou une perte de contrôle reste mon incident ; sans réaction de ma part, ma sortie est à moi.

    À appeler après le verdict d'iRacing (`qualify_faults`), qui dit ce qu'est vraiment ma faute."""
    dodges = [e for e in events if dodged(e)]
    reached = {id(d): next((e.peak_s for e in events if e.type == "overtake" and (e is d or e.caused_by is d)),
                           d.incident_window[0] + (d.details.get("gap_s") or 0)) for d in dodges}
    for m in events:
        if (m.iracing_type or m.type) not in ("off_track", "mistake") or not m.incident_window or m.caused_by:
            continue
        near = [d for d in dodges if d.incident_window[0] <= m.incident_window[0] and abs(m.incident_window[0] - reached[id(d)]) <= DODGE_S]
        if near:
            m.caused_by = max(near, key=lambda d: d.incident_window[0])
