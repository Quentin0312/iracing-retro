"""Le plan de montage (plan.json, docs/format-montage.md) lu et contrôlé, et les morceaux de clip qu'il
demande."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..formats import MONTAGE_PLAN, FormatError, read_json

TITRES_PAR_TYPE = {
    "depart": "Départ",
    "depassement_fait": "Dépassement",
    "depassement_subi": "Dépassé",
    "bataille": "Bataille",
    "defense": "Défense",
    "incident": "Incident",
    "incident_evite": "Incident évité",
    "sortie_piste": "Sortie de piste",
    "dernier_tour": "Dernier tour",
    "arrivee": "Arrivée",
    "meilleur_tour": "Meilleur tour",
    "sortie_stand": "Sortie des stands",
}


class ErreurPlan(ValueError):
    """Plan de montage invalide."""


@dataclass
class Ralenti:
    debut_s: float
    fin_s: float
    facteur: float


@dataclass
class Moment:
    index: int
    type: str
    titre: str
    clip: Path
    clip_debut_session_s: float
    debut_s: float | None
    fin_s: float | None
    ralentis: list[Ralenti] = field(default_factory=list)
    donnees: list[dict] = field(default_factory=list)
    note: str = ""
    bandeaux: list[dict] = field(default_factory=list)
    tours_total: int | None = None   # celui de sa course, quand le plan en réunit plusieurs


@dataclass
class Plan:
    moments: list[Moment]
    tours_total: int | None
    course: dict


def _nombre(d: dict, cle: str, ctx: str, defaut=None):
    v = d.get(cle, defaut)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ErreurPlan(f"{ctx} : « {cle} » doit être un nombre")
    return float(v)


def charger_plan(chemin: Path) -> Plan:
    chemin = Path(chemin)
    if not chemin.exists():
        raise ErreurPlan(f"plan introuvable : {chemin}")
    brut = read_json(chemin)
    if brut is None:
        raise ErreurPlan(f"{chemin} n'est pas un JSON valide")
    try:
        brut = MONTAGE_PLAN.check(brut)
    except FormatError as e:
        raise ErreurPlan(f"version de plan non prise en charge : {e}") from e
    course = brut.get("course") or {}
    tours_total = course.get("tours_total")
    moments_bruts = brut.get("moments")
    if not isinstance(moments_bruts, list) or not moments_bruts:
        raise ErreurPlan("le plan doit contenir une liste « moments » non vide")

    moments = []
    for i, m in enumerate(moments_bruts):
        ctx = f"moment {i + 1}"
        if "clip" not in m:
            raise ErreurPlan(f"{ctx} : « clip » manquant")
        clip = Path(m["clip"])
        if not clip.is_absolute():
            clip = (chemin.parent / clip).resolve()
        if not clip.exists():
            raise ErreurPlan(f"{ctx} : clip introuvable : {clip}")
        typ = m.get("type", "")
        debut = _nombre(m, "debut_s", ctx)
        fin = _nombre(m, "fin_s", ctx)
        if debut is not None and fin is not None and fin <= debut:
            raise ErreurPlan(f"{ctx} : fin_s doit être après debut_s")
        clip_t0 = _nombre(m, "clip_debut_session_s", ctx, debut if debut is not None else 0.0)
        if debut is not None and debut < clip_t0 - 1e-6:
            raise ErreurPlan(f"{ctx} : debut_s est avant le début du clip")
        ralentis = []
        for r in m.get("ralentis", []) or []:
            rd, rf = _nombre(r, "debut_s", ctx), _nombre(r, "fin_s", ctx)
            fac = _nombre(r, "facteur", ctx, 0.5)
            if rd is None or rf is None or rf <= rd:
                raise ErreurPlan(f"{ctx} : ralenti avec debut_s/fin_s invalides")
            if not 0.1 <= fac <= 1.0:
                raise ErreurPlan(f"{ctx} : facteur de ralenti entre 0,1 et 1 attendu")
            ralentis.append(Ralenti(rd, rf, fac))
        ralentis.sort(key=lambda r: r.debut_s)
        for a, b in zip(ralentis, ralentis[1:]):
            if b.debut_s < a.fin_s:
                raise ErreurPlan(f"{ctx} : deux ralentis se chevauchent")
        donnees = sorted((d for d in m.get("donnees", []) or [] if "t" in d), key=lambda d: d["t"])
        bandeaux = []
        for b in m.get("bandeaux", []) or []:
            t = _nombre(b, "t", ctx)
            if t is None or not b.get("titre"):
                raise ErreurPlan(f"{ctx} : chaque bandeau demande « t » et « titre »")
            bandeaux.append({"t": t, "titre": b["titre"], "note": b.get("note", "") or "", "rythme": b.get("rythme")})
        bandeaux.sort(key=lambda b: b["t"])
        moments.append(Moment(
            index=i, type=typ, titre=m.get("titre") or TITRES_PAR_TYPE.get(typ, typ.replace("_", " ").capitalize()),
            clip=clip, clip_debut_session_s=clip_t0, debut_s=debut, fin_s=fin,
            ralentis=ralentis, donnees=donnees, note=m.get("note", "") or "", bandeaux=bandeaux,
            tours_total=m.get("tours_total"),
        ))
    return Plan(moments=moments, tours_total=tours_total, course=course)


def bornes_session(m: Moment, duree_clip: float) -> tuple[float, float]:
    """Début et fin du moment en temps de session, bornés au clip."""
    fin_clip = m.clip_debut_session_s + duree_clip
    debut = m.debut_s if m.debut_s is not None else m.clip_debut_session_s
    fin = m.fin_s if m.fin_s is not None else fin_clip
    debut = max(debut, m.clip_debut_session_s)
    fin = min(fin, fin_clip)
    if fin - debut < 0.5:
        raise ErreurPlan(f"moment {m.index + 1} : moins de 0,5 s de vidéo disponible dans le clip")
    return debut, fin


def morceaux(m: Moment, debut: float, fin: float) -> list[tuple[float, float, float]]:
    """Découpe [debut, fin] en morceaux (début, fin, facteur), en secondes
    relatives au début du moment. Facteur 1 = vitesse normale."""
    res, t = [], debut
    for r in m.ralentis:
        a, b = max(r.debut_s, debut), min(r.fin_s, fin)
        if b - a < 0.1:
            continue
        if a - t > 0.05:
            res.append((t - debut, a - debut, 1.0))
        res.append((a - debut, b - debut, r.facteur))
        t = b
    if fin - t > 0.05 or not res:
        res.append((t - debut, fin - debut, 1.0))
    return res
