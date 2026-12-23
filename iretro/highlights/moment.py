"""D'un événement à un moment fort : ce qu'on en filme, avec quelle caméra et quels ralentis."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..events import Event
from .names import MOMENT_DETAILS, legacy

# Rôles de caméra, groupes iRacing et règle « jamais de TV » : iretro.cameras.
AUTO_ROLE = "auto"   # caméra choisie instant par instant selon l'écart (GapCameras)
# Caméra selon la situation (décision du 20/12/2026). Sur un incident, toujours la Chase.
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
    return "incident"   # erreur, sortie de piste, incident, incident évité


def slow_motion(e: Event) -> list[tuple[float, float]]:
    """Ralentis d'un événement : un contact, un choc avec dégâts, un incident compté par iRacing
    sans ralentissement repéré, une arrivée très serrée."""
    t0 = e.peak_s
    if "contact_probable" in e.tags:
        return [(t0 - 1.5, t0 + 2.5)]
    if "choc_avec_degats" in e.tags:
        return [(t0 - 2.0, t0 + 2.0)]
    if e.type == "incident" and ("points" in e.details or e.details.get("marqueur_replay")):
        return [(t0 - 1.5, t0 + 2.5)]
    if e.type == "arrivee" and e.details["ecart_s"] < 0.3:
        return [(t0 - 1.5, t0 + 1.0)]
    return []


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
    filmé comme un contact (ralenti)."""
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
                 key_windows=[(a, b) for a, b in e.get("key_windows") or []])


def moment_of(e: Event) -> Moment:
    """Le moment fort d'un événement : l'événement, filmé sur toute sa durée avec la caméra de sa
    situation, et ses ralentis (noms de moments.json)."""
    e = legacy(e)
    return Moment(e.type, e.start_s, e.end_s, e.peak_s, e.score, lap=e.lap, opponent=e.opponent,
                  camera_plan=[(e.start_s, e.end_s, CAMERA_BY_SITUATION[situation(e)])], slow_motion=slow_motion(e),
                  tags=e.tags, details=e.details, position_before=e.position_before, position_after=e.position_after,
                  key_windows=e.key_windows)
