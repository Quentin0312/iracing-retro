"""Un événement de ma course, tel que les détecteurs le trouvent (`output.py` l'écrit dans events.json).

Il dit ce qui s'est passé (type, instants, adversaire, places, étiquettes, chiffres) et son importance
(`score`, de 0 à 100) ; il ne dit ni la caméra, ni les ralentis, ni le découpage en clips, qui restent
au montage (`highlights`)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Event:
    """Un événement de ma course. `type`, `tags` et `details` portent les noms d'events.json, en
    anglais ; le montage les traduit dans les noms de moments.json (`highlights.names.legacy`).

    Les champs après `pieces` n'existent que dans events.json (le montage ne les lit pas) :
    ma réaction à l'incident d'une autre voiture, l'événement qui a causé celui-ci (règle 2 : une
    conséquence se montre dans sa cause), les chiffres qui justifient ce jugement (`evidence`,
    clés anglaises, ajoutés aux `details` d'events.json) et d'où il vient."""
    type: str
    start_s: float
    end_s: float
    peak_s: float
    score: int
    lap: int | None = None
    opponent: int | None = None
    tags: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    position_before: int | None = None
    position_after: int | None = None
    key_windows: list[tuple[float, float]] = field(default_factory=list)  # passages les plus serrés d'une bataille
    # bataille réunie (`join_battles`) : début, fin et instant fort de chacun de ses morceaux
    pieces: list[tuple[float, float, float]] = field(default_factory=list)
    my_reaction: str | None = None   # reaction.NONE, REACTION ou CONTACT ; None si aucun incident d'un autre
    cost_s: float | None = None      # temps que j'y perds face à mon rythme habituel à cet endroit
    caused_by: Event | None = field(default=None, repr=False, compare=False)
    evidence: dict = field(default_factory=dict)
    sources: list[str] = field(default_factory=lambda: ["replay"])
    iracing_type: str | None = None  # type de faute selon le verdict d'iRacing du tour (règle 3, `verdict.py`)
    corner: str | None = None        # virage de l'analyse de performance (« V4 »), pour une attaque ou une défense
    confidence: str = "measured"     # "measured", ou "probable" (attaque ou défense, déduites et non mesurées)
    children: list[Event] = field(default_factory=list, repr=False, compare=False)  # moments d'une bataille
    counted: bool | None = None      # dépassement fait ou subi qui compte comme tel (règles 2 et 5, `link_causes`)
    number: int | None = None        # rang dans le replay seul, dont vient l'`id` d'events.json (e07 : 7)
    # incident (le mien ou celui de l'adversaire) : de la perte de contrôle au retour à un rythme normal
    incident_window: tuple[float, float] | None = field(default=None, repr=False, compare=False)
    # ma faute : hausses du compteur d'incidents d'iRacing qui sont les siennes, hors contact (`impacts.count_points`) ; None : inconnu
    counted_points: list | None = field(default=None, repr=False, compare=False)

    @property
    def bare_shock(self) -> bool:
        """Un contact qui ne m'a pas ralenti : sa fenêtre se réduit à l'instant du choc (`impacts.py`)."""
        return self.incident_window is not None and self.incident_window[0] == self.incident_window[1]
