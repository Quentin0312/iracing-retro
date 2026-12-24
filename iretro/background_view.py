"""Ce que montre l'icône près de l'horloge : l'analyse en cours, ce qui attend, le résultat de la dernière.

Servi par le serveur local (`GET /api/background`) à la fenêtre Electron (app/electron/background.ts), qui le
redemande toutes les quelques secondes tant que l'appli tourne : la réponse doit rester légère. Pendant une course
(`sim_open` sans analyse), rien d'autre n'est lu. Aucun texte ici : l'appli écrit les libellés.
Schéma : docs/schemas/background-view.schema.json ; adresses : docs/api.md.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import analyses_view, batch_state

FORMAT = "iretro.background-view"
VERSION = "1.0"


def last_run(root: Path, view: dict) -> dict | None:
    """La dernière analyse finie et ses courses, d'après l'historique de la page Analyses. Une course arrêtée à la
    demande n'y est pas (elle est redevenue comme avant). None si aucune n'a tourné, ou si elle tourne encore."""
    runs = batch_state.runs(root / "lot")
    if not runs or view["running"]:
        return None
    start = runs[-1][0]
    entries = batch_state.load_state(root / "lot")["replays"]
    mine = {Path(name).stem for name, e in entries.items() if str(e.get("dernier_essai") or "") >= start.isoformat()}
    races = [{"id": r["id"], "track": r["track"], "ready": r["status"] == "ready", "reason": r.get("reason")}
             for night in view["history"] for r in night["races"] if r["id"] in mine]
    return {"started": start.isoformat(timespec="seconds"), "races": races}


def build(root: Path, *, replays: Callable[[], list[tuple[str, float]]], sim_open: Callable[[], bool],
          moving: bool = False, can_run: bool = False, now: datetime | None = None) -> dict:
    """La vue. `replays` et `sim_open` sont appelés seulement s'il le faut."""
    root = Path(root)
    out = {"format": FORMAT, "version": VERSION, "sim_open": sim_open(), "moving": moving,
           "running": None, "waiting": 0, "can_run": False, "last_run": None}
    if out["sim_open"] and (moving or batch_state.read_lock(root / "lot") is None):
        return out
    view = analyses_view.build(root, now, replays=replays(), moving=moving, can_run=can_run, measure_disk=False)
    return out | {"running": view["running"], "waiting": len(view["queue"]), "can_run": view["can_run"],
                  "last_run": last_run(root, view)}


__all__ = ["FORMAT", "VERSION", "build", "last_run"]
