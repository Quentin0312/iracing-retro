"""Ce que montre l'icône près de l'horloge : l'analyse en cours, ce qui attend, le résultat de la dernière.

Servi par le serveur local (`GET /api/background`) à la fenêtre Electron (app/electron/background.ts), qui le
redemande toutes les quelques secondes tant que l'appli tourne : la réponse doit rester légère. Pendant une course
(`sim_open` sans analyse, ou avec une analyse qui attend qu'iRacing se ferme), rien d'autre n'est lu. Aucun texte ici : l'appli écrit les libellés.
Schéma : docs/schemas/background-view.schema.json ; adresses : docs/api.md.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import analyses_view, batch_state

FORMAT = "iretro.background-view"
# 1.1 : running suit iretro.analyses-view 1.5 (étape plus_rapide, ready_at null) ; last_run donné dès que ses courses sont prêtes
VERSION = "1.1"


def waiting_for_sim(root: Path, lock: dict) -> bool:
    """Le lot tient son verrou mais n'a commencé aucune course : iRacing ouvert est alors la course de Quentin,
    que le lot attend (2 h au plus), et pas une capture."""
    entries = batch_state.load_state(root / "lot")["replays"]
    return bool(lock["started"]) and not any(str(e.get("dernier_essai") or "") >= lock["started"] for e in entries.values())


def last_run(root: Path, view: dict) -> dict | None:
    """La dernière analyse finie et ses courses, d'après l'historique de la page Analyses. Une course arrêtée à la
    demande n'y est pas (elle est redevenue comme avant). `ended` la distingue des autres : deux analyses lancées
    dans la même minute partagent leur journal. `blocked` : allée au bout sans pouvoir traiter une seule des courses
    qui attendent (écran virtuel absent, disque plein) ; un arrêt demandé, lui, n'avance pas la date du lot. None si aucune n'a tourné, ou si elle tourne encore ; une analyse
    dont toutes les courses sont prêtes, et qui ne fait plus que filmer leurs plus rapides, y est déjà."""
    runs = batch_state.runs(root / "lot")
    if not runs or (view["running"] and view["running"]["ready_at"]):
        return None
    start, end = runs[-1]
    state = batch_state.load_state(root / "lot")
    entries = state["replays"]
    mine = {Path(name).stem for name, e in entries.items() if str(e.get("dernier_essai") or "") >= start.isoformat()}
    races = [{"id": r["id"], "track": r["track"], "ready": r["status"] == "ready", "reason": r.get("reason")}
             for night in view["history"] for r in night["races"] if r["id"] in mine]
    finished = str(state.get("dernier_lot") or "") >= start.isoformat()
    return {"started": start.isoformat(timespec="seconds"), "ended": end.isoformat(), "races": races,
            "blocked": finished and not mine and bool(view["queue"])}


def build(root: Path, *, replays: Callable[[], list[tuple[str, float]]], sim_open: Callable[[], bool],
          moving: bool = False, can_run: bool = False, now: datetime | None = None) -> dict:
    """La vue. `replays` et `sim_open` sont appelés seulement s'il le faut."""
    root = Path(root)
    out = {"format": FORMAT, "version": VERSION, "sim_open": sim_open(), "moving": moving,
           "running": None, "waiting": 0, "can_run": False, "last_run": None}
    if out["sim_open"]:
        lock = batch_state.read_lock(root / "lot")
        if moving or lock is None or waiting_for_sim(root, lock):
            return out
    view = analyses_view.build(root, now, replays=replays(), moving=moving, can_run=can_run, measure_disk=False)
    return out | {"running": view["running"], "waiting": len(view["queue"]), "can_run": view["can_run"],
                  "last_run": last_run(root, view)}


__all__ = ["FORMAT", "VERSION", "build", "last_run"]
