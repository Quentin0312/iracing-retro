"""Caméras d'iRacing : rôles de caméra, groupes iRacing et règle « jamais de TV ».

Seul endroit de la règle des caméras, lu par la détection des moments forts (`highlights`, qui
choisit un rôle par instant) et par la capture (`course_entiere`, `scan_replay`,
`synchro`, qui filment). La capture n'a ainsi pas à charger la détection pour savoir quelle caméra
est permise. Portable : aucun import d'iRacing ni de Windows (la liste des groupes d'un replay se lit
par `common.camera_groups`).

Rôles de caméra -> groupes iRacing, par ordre de préférence.
Décision du 19/12/2026 : uniquement des caméras qui suivent ma voiture. Jamais de TV.
Décision du 20/12/2026 (Quentin) : deux caméras stables d'iRacing.
- « chase » : la Chase, derrière ma voiture ;
- « chase_back » (Chase reculée) : la Far Chase, où l'on voit aussi la voiture juste
  derrière ou à côté. Abaissée dans l'outil caméra là où un réglage existe (Oulton Park),
  d'origine ailleurs.
- « above » (vue d'hélicoptère) : la Chopper, seulement pour un choc en chaîne, quand une voiture en
  pousse une autre contre la mienne (décision de Quentin du 25/12/2026, sur trois essais filmés) : c'est
  la seule vue où l'on voit les trois voitures. Partout ailleurs, elle reste interdite.
Pas d'autre caméra lointaine : essayée le 20/12 (Gyro 50 m derrière, en téléobjectif), elle
tremble et ne montre la voiture qui suit qu'à moins de 0,6 s. Pas de vue vers l'arrière
(Rear Chase) : le sujet passerait sur l'adversaire. Pas de caméra roue.
"""
from __future__ import annotations

CAMERA_GROUPS = {
    "chase": ["Chase", "Far Chase"],
    "chase_back": ["Far Chase", "Chase"],
    "above": ["Chopper", "Far Chase"],
}
DEFAULT_ROLE = "chase"
# Ordre de priorité quand deux caméras se disputent un instant : la plus large l'emporte
CAMERA_PRIORITY = {"chase": 0, "chase_back": 1, "above": 2}
# Groupes interdits, même en dernier recours (comparaison sur le début du nom)
FORBIDDEN_GROUPS = ("tv", "blimp", "chopper", "scenic", "pit lane", "pit")
# Seule exception : un groupe interdit partout, permis pour ce rôle-là
ROLE_EXCEPTIONS = {"above": "chopper"}


def is_forbidden(group: str, role: str | None = None) -> bool:
    """Caméra interdite (TV, vue lointaine, stand) : jamais filmée, même en dernier recours. role : le rôle
    qui la demande dans le plan de caméras, s'il y en a un (ROLE_EXCEPTIONS)."""
    if role in ROLE_EXCEPTIONS and (group or "").strip().lower() == ROLE_EXCEPTIONS[role]:
        return False
    return (group or "").strip().lower().startswith(FORBIDDEN_GROUPS)


def camera_group(role: str, available: list[dict]) -> str:
    """Groupe iRacing pour un rôle. Ne renvoie jamais une caméra TV ou lointaine (sauf ROLE_EXCEPTIONS) :
    si aucun candidat n'existe, on prend Chase puis toute caméra autorisée.
    available : groupes du replay, `[{"num", "name"}]` (`common.camera_groups`)."""
    names = {(g.get("name") or "").lower(): g.get("name") for g in available}
    wanted = [c for c in CAMERA_GROUPS.get(role, []) + CAMERA_GROUPS[DEFAULT_ROLE] if not is_forbidden(c, role)]
    for cand in wanted:
        if not names or cand.lower() in names:
            return names.get(cand.lower(), cand)
    allowed = [n for n in names.values() if not is_forbidden(n)]
    return allowed[0] if allowed else wanted[0]
