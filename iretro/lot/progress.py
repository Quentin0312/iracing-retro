"""Où en est chaque replay dans etat.json : étapes, avancement, statut.

Fonctions pures, testées sans Windows. Lecture et écriture de etat.json, choix des courses, verrou :
iretro.batch_state.
"""
from __future__ import annotations

from datetime import datetime

from .. import batch_state
from .journal import log

OK, ECHEC, IGNOREE, ABSENT = batch_state.OK, batch_state.FAILED, batch_state.SKIPPED, batch_state.MISSING
CODE_COURSE_RATEE = 3               # code de retro : moments forts faits, course entière ratée
CODE_SPECTATEUR = 5                 # code de retro : replay enregistré en spectateur, ma voiture n'y roule pas
CODE_SANS_COURSE = 6                # code de retro : replay d'une séance sans course (essais libres…)
CODE_DEJA_FILMEE = 8                # code de retro : course déjà filmée, depuis un autre fichier de replay
# Replay écarté sans être retenté : code de retro -> statut, raison au journal
ECARTES = {
    CODE_SPECTATEUR: (batch_state.SPECTATED, "Replay enregistré en spectateur : ma voiture n'y roule pas, il n'est pas analysé."),
    CODE_SANS_COURSE: (batch_state.NO_RACE, "Séance sans course (essais libres, qualification…) : ce replay n'est pas analysé."),
    CODE_DEJA_FILMEE: (batch_state.DUPLICATE, "Course déjà filmée depuis un autre replay : elle n'est ni refilmée ni comptée deux fois."),
}


def noter_avancement(e: dict, courante: str | None = None, finie: str | None = None, sauver=None, maintenant=None) -> None:
    """Avancement du replay en cours, lu par la page Analyses (docs/format-lot-etat.md) :
    e["progress"] = {"current": étape en cours ou None, "current_since": heure de début,
    "finished": {étape: heure de fin}}. Sauvé tout de suite : l'état reste lisible pendant le lot."""
    p = e.setdefault("progress", {"current": None, "current_since": None, "finished": {}})
    ts = (maintenant or datetime.now()).isoformat(timespec="seconds")
    if finie:
        p["finished"][finie] = ts
    if courante != p.get("current") or finie:
        p["current"], p["current_since"] = courante, (ts if courante else None)
    if sauver:
        sauver()


def debut_etape(e: dict) -> float | None:
    """Début (time.time) de l'étape en cours notée dans l'avancement du replay, None si inconnu."""
    since = (e.get("progress") or {}).get("current_since")
    try:
        return datetime.fromisoformat(since).timestamp() if since else None
    except (TypeError, ValueError):
        return None


def statut_final(etapes: dict) -> str:
    """fait : tout ce qui demande le simulateur est fait (l'extraction peut attendre son module)."""
    if all(etapes.get(k) in (OK, IGNOREE) for k in ("archive", "retro", "course")) \
            and etapes.get("compression", IGNOREE) in (OK, IGNOREE) \
            and etapes.get("extraction") in (OK, ABSENT, IGNOREE):
        return "fait"
    return "echec"


def etapes_apres_retro(code: int, course_demandee: bool) -> dict:
    """Code de sortie de retro -> état des étapes retro et course."""
    if code == 0:
        return {"retro": OK, "course": OK if course_demandee else IGNOREE}
    if code == CODE_COURSE_RATEE:
        return {"retro": OK, "course": ECHEC}
    if code in ECARTES:
        return {"retro": IGNOREE, "course": IGNOREE}
    return {"retro": ECHEC, "course": ECHEC if course_demandee else IGNOREE}


def garder_en_attente(etat: dict, noms: list[str]) -> None:
    """Courses que ce lot ne traitera pas : une entrée à elles, pour rester à analyser."""
    for nom in noms:
        etat["replays"].setdefault(nom, {"essais": 0, "etapes": {}})
        log(f"  {nom} reprendra à la prochaine analyse.")


def afficher_etat(etat: dict) -> None:
    print(f"Dernier lot : {etat.get('dernier_lot') or 'jamais'}")
    for nom, e in sorted(etat["replays"].items(), key=lambda kv: kv[1].get("dernier_essai", "")):
        et = ", ".join(f"{k} {v}" for k, v in e.get("etapes", {}).items())
        print(f"  {e.get('statut', '?'):10} {nom}  ({e.get('essais', 0)} essai(s) ; {et})"
              + (f"  -> {e['erreur']}" if e.get("erreur") else ""))
