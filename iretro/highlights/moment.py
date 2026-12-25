"""D'un événement à un moment fort : ce qu'on en filme, avec quelle caméra et quels ralentis."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..cameras import CAMERA_PRIORITY
from ..events import Event
from .names import MOMENT_DETAILS, legacy

# Rôles de caméra, groupes iRacing et règle « jamais de TV » : iretro.cameras.
CONTACTS = ("contact", "chain_contact")   # situations où une autre voiture me touche
AUTO_ROLE = "auto"   # caméra choisie instant par instant selon l'écart (GapCameras)
# Caméra selon la situation (décision du 20/12/2026). Quand je perds le contrôle seul, la Chase, au plus
# près de ma voiture ; quand une autre voiture me touche, la Chase reculée, pour voir qui pousse qui avant
# et pendant le choc (décision du 25/12, course du 24/12 filmée en Chase 1,3 s avant d'être percuté).
# Partout ailleurs, la caméra suit l'écart réel avec la voiture de derrière ou de devant
# (GapCameras) : voiture à moins de 0,5 s derrière ou côte à côte = Chase reculée ;
# sinon Chase (attaque devant, personne derrière, voiture trop loin pour être vue).
CAMERA_BY_SITUATION = {
    "attack": AUTO_ROLE,
    "defense": AUTO_ROLE,
    "start": AUTO_ROLE,
    "finish": AUTO_ROLE,
    "pit_exit": AUTO_ROLE,
    "incident": "chase",
    "contact": "chase_back",
    "chain_contact": "above",   # une voiture en pousse une autre contre la mienne : vue d'hélicoptère (chain.py)
    "unseen_incident": AUTO_ROLE,
}


@dataclass
class Moment:
    type: str
    start_s: float
    end_s: float
    peak_s: float
    score: int
    lap: int | None = None
    opponent: int | None = None
    camera_plan: list[tuple[float, float, str]] = field(default_factory=list)
    slow_motion: list[tuple[float, float]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    position_before: int | None = None
    position_after: int | None = None
    key_windows: list[tuple[float, float]] = field(default_factory=list)  # sous-fenêtres à garder (batailles longues)
    pieces: list[tuple[float, float, float]] = field(default_factory=list)  # morceaux d'une bataille réunie
    situation: str = ""   # clé de CAMERA_BY_SITUATION

    def film_as(self, situation: str) -> None:
        """Filme tout le moment avec la caméra de cette situation."""
        self.situation = situation
        self.camera_plan = [(self.start_s, self.end_s, CAMERA_BY_SITUATION[situation])]


def situation(e: Event) -> str:
    """La situation d'un événement, qui choisit sa caméra (CAMERA_BY_SITUATION)."""
    if e.type == "depart":
        return "start"
    if e.type == "depassement_gagne":
        return "attack"
    if e.type == "depassement_perdu":
        # dépassé pendant mon propre incident : on filme l'incident, pas une défense
        return "incident" if "pendant_mon_incident" in e.tags else "defense"
    if e.type == "bataille":
        return "defense" if e.details.get("role") == "defense" else "attack"
    if e.type == "arrivee":
        return "finish"
    if e.type == "sortie_stand":
        return "pit_exit"
    if "contact_probable" in e.tags:
        return "contact"
    if e.type == "incident" and (e.details.get("marqueur_replay") or e.details.get("points")):
        return "unseen_incident"   # noté par iRacing sans que je ralentisse : pas une perte de contrôle, souvent un contact
    return "incident"   # erreur, sortie de piste, incident, incident évité


def slow_motion(e: Event) -> list[tuple[float, float]]:
    """Ralenti d'un événement : seulement un choc contre un mur ou un obstacle (décisions de Quentin des 20
    et 21/12). Partout ailleurs, contact avec une voiture, évitement, arrivée serrée, le temps réel :
    le ralenti casse l'action.

    Un tel choc abîme la voiture (seul indice qui le date dans le replay), sans voiture contre la mienne ni
    contact avec un mur démenti par iRacing. Un contact qu'iRacing note sur le tour sans qu'on sache à quel
    instant reste en temps réel : ralentir au mauvais moment serait pire."""
    noted = e.evidence.get("iracing_events")
    if "choc_avec_degats" not in e.tags or "contact_probable" in e.tags or (noted is not None and "contact" not in noted):
        return []
    return [(e.peak_s - 2.0, e.peak_s + 2.0)]


def battle_role(e: dict, by_id: dict[str, dict]) -> str | None:
    """Le rôle d'une bataille d'events.json : celui de ses moments (règle 4 : attaque ou défense
    probables dans un virage), quand ils disent tous la même chose ; None sinon (pas d'analyse des
    virages, côte à côte seulement, ou attaque et défense mêlées)."""
    roles = {by_id[c]["kind"] for c in e.get("children") or [] if c in by_id} & {"attack", "defense"}
    return roles.pop() if len(roles) == 1 else None


def event_of(e: dict, by_id: dict[str, dict]) -> Event:
    """L'événement d'une entrée d'events.json, tel que le montage le lit (noms anglais) : son type
    (`kind`, qualifié par ma réaction et le verdict d'iRacing), ses étiquettes et les détails que le
    montage connaît (les chiffres qui justifient le jugement, `evidence`, restent dans events.json).
    Une bataille reçoit le rôle de ses moments ; l'incident où j'ai touché la voiture d'un autre est
    un contact. Le verdict d'iRacing du tour suit dans `evidence`, pour le ralenti."""
    tags = list(e.get("tags") or [])
    details = {k: v for k, v in (e.get("details") or {}).items() if k in MOMENT_DETAILS}
    if e["kind"] == "battle" and (role := battle_role(e, by_id)):
        tags.append(role)
        details["role"] = role
    if e["kind"] == "incident" and e.get("my_reaction") == "contact" and "probable_contact" not in tags:
        tags.append("probable_contact")
    return Event(e["kind"], e["start_s"], e["end_s"], e["peak_s"], int(e["score"]), lap=e.get("lap"),
                 opponent=(e.get("opponent") or {}).get("car_idx"), tags=tags, details=details,
                 position_before=e.get("position_before"), position_after=e.get("position_after"),
                 key_windows=[(a, b) for a, b in e.get("key_windows") or []],
                 pieces=[(p["start_s"], p["end_s"], p["peak_s"]) for p in (e.get("details") or {}).get("pieces") or []],
                 evidence={k: v for k, v in (e.get("details") or {}).items() if k == "iracing_events"})


def moment_of(e: Event) -> Moment:
    """Le moment fort d'un événement : l'événement, filmé sur toute sa durée avec la caméra de sa
    situation, et ses ralentis (noms de moments.json)."""
    e = legacy(e)
    where = situation(e)
    return Moment(e.type, e.start_s, e.end_s, e.peak_s, e.score, lap=e.lap, opponent=e.opponent,
                  camera_plan=[(e.start_s, e.end_s, CAMERA_BY_SITUATION[where])], slow_motion=slow_motion(e),
                  tags=e.tags, details=e.details, position_before=e.position_before, position_after=e.position_after,
                  key_windows=e.key_windows, pieces=e.pieces, situation=where)


def follow_contacts(moments: list[Moment]) -> None:
    """Dépassé pendant mon propre incident : la caméra de cet incident. Quand c'est un contact, la sienne
    dès le début du dépassement, pour ne pas passer en Chase juste avant le choc (en place)."""
    contacts = [m for m in moments if m.situation in CONTACTS]
    for m in moments:
        if m.type != "depassement_perdu" or m.situation != "incident":
            continue
        during = [c for c in contacts if m.start_s <= c.end_s and c.start_s <= m.end_s]
        if during:
            m.film_as(max(during, key=lambda c: CAMERA_PRIORITY[CAMERA_BY_SITUATION[c.situation]]).situation)
