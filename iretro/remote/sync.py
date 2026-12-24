"""Envoi du PC vers la page web : étoiles reprises, données et interface envoyées, copies de Mes moments déposées.

    python -m iretro.remote.sync                          envoyer ce qui a changé
    python -m iretro.remote.sync --regler https://…       relier ce PC à la page (demande le jeton du PC)

Sans adresse réglée (`[distance]` de config.toml), rien ne part jamais. Lancé à la fin de chaque analyse de nuit et,
quand l'appli est ouverte, dès que quelque chose change (`watch`). Il s'arrête de lui-même si iRacing s'ouvre : ce
qui est déjà en ligne y reste, la suite partira la prochaine fois. Déroulé : docs/acces-distance.md.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from .. import batch_state, moments_view
from ..config import REPO_DIR, ErreurConfig, config, write_setting
from ..ffmpeg import Outils, trouver_outils
from ..formats import FormatError, dumps
from . import clips
from .one_send import only_one, stop_asked
from .publication import CACHE_DIR, DIST, EMPTY, Builder

TIMEOUT_S = 60
STOP_CHECK_S = 1.0               # pendant un dépôt
STOP_LIMIT_S = 10                # prévenu depuis plus longtemps (réseau muet) : on sort sans attendre
ROOM_WAIT_S = 30                 # le temps que le VPS efface les copies qui ne servent plus
WATCH_EVERY_S = 60
RETRY_S = 15 * 60                # rien de neuf sur le PC (les étoiles posées à distance sont reprises), ou envoi refusé


class SyncError(Exception):
    """L'envoi ne peut pas se faire ; le message dit pourquoi."""


class Stopped(Exception):
    """iRacing vient de s'ouvrir, ou l'appli a besoin des fichiers : on s'efface."""


# ---------------------------------------------------------------- le VPS vu du PC
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Le jeton ne suit jamais une redirection vers une autre adresse."""

    def redirect_request(self, *args, **kwargs):
        return None


class Site:
    def __init__(self, address: str, token: str):
        parts = urlsplit(address)
        if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost"):
            raise SyncError(f"adresse refusée, elle doit commencer par https:// : {address}")
        self.address, self.token = address.rstrip("/"), token
        self._open = urllib.request.build_opener(_NoRedirect).open

    def _send(self, method: str, path: str, body: bytes, content_type: str) -> dict:
        request = urllib.request.Request(self.address + path, data=body, method=method,
                                         headers={"Authorization": f"Bearer {self.token}", "Content-Type": content_type})
        try:
            with self._open(request, timeout=TIMEOUT_S) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                reason = json.loads(e.read(2000)).get("error")
            except (ValueError, AttributeError):
                reason = None
            raise SyncError(f"la page a refusé ({e.code}) : {reason or e.reason}") from e
        except (OSError, ValueError) as e:
            raise SyncError(f"page injoignable : {e}") from e

    def post(self, path: str, doc: dict) -> dict:
        return self._send("POST", path, dumps(doc, compact=True), "application/json")

    def put_file(self, sha: str, data: bytes) -> None:
        self._send("PUT", f"/sync/files/{sha}", data, "application/octet-stream")

    @staticmethod
    def upload(url: str, source: Path, check: Callable[[], None] = lambda: None) -> int:
        """Dépose une copie dans le stockage, à l'adresse signée par le VPS. Rend sa taille."""
        size = source.stat().st_size
        with _Checked(source, check) as f:
            request = urllib.request.Request(url, data=f, method="PUT", headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_S):
                    return size
            except urllib.error.HTTPError as e:
                raise SyncError(f"stockage en ligne : dépôt refusé ({e.code})") from e
            except OSError as e:
                raise SyncError(f"stockage en ligne injoignable : {getattr(e, 'reason', e)}") from e


class _Checked:
    """Un fichier en cours de dépôt, lu par petits morceaux : `check` peut l'arrêter en route."""

    def __init__(self, path: Path, check: Callable[[], None]):
        self._file, self._check, self._last = path.open("rb"), check, time.monotonic()

    def read(self, size: int = -1) -> bytes:
        if time.monotonic() - self._last > STOP_CHECK_S:
            self._check()
            self._last = time.monotonic()
        return self._file.read(size)

    def __enter__(self) -> _Checked:
        return self

    def __exit__(self, *_) -> None:
        self._file.close()


# ---------------------------------------------------------------- un envoi
def run(root: Path, site: Site, tools: Outils, *, dist: Path = DIST, stop: Callable[[], bool] = lambda: False,
        say: Callable[[str], None] = print) -> dict:
    """Un envoi complet. Les données d'abord, les copies ensuite : la page est à jour en quelques secondes,
    même quand il y a des dizaines de vidéos à préparer. Rend ce qui est parti."""
    def check() -> None:
        if stop():
            raise Stopped

    root = Path(root)
    waiting = site.post("/sync/plan", {"publication": EMPTY})
    taken = moments_view.apply_stars(root, waiting["stars"])
    if waiting["stars"]:                        # dit tout de suite : un envoi arrêté ici ne les reprendrait pas deux fois
        site.post("/sync/stars", {"last": waiting["stars_last"]})
    check()
    builder = Builder(root, tools, dist, say, check).build()
    check()
    wanted = builder.wanted(waiting["max_bytes"])
    plan = site.post("/sync/plan", {"publication": builder.document({m["id"]: path for path, m in wanted})})
    to_upload = {c["path"]: c["url"] for c in plan["clips"]}
    online = {m["id"]: path for path, m in wanted if path not in to_upload} if waiting["max_bytes"] is not None else {}
    sent = {"files": _publish(site, builder, online, waiting["stars_last"], check), "clips": 0, "stars": taken}

    failed, used = 0, plan["used_bytes"]
    try:
        for path, m in wanted:
            if path not in to_upload:
                continue
            check()
            if used + clips.max_bytes(m) > waiting["max_bytes"]:
                used = _make_room(site, builder, online, waiting, waiting["max_bytes"] - clips.max_bytes(m), check)
                if used is None:
                    say("Stockage en ligne plein le temps d'effacer les anciennes copies : la suite partira plus tard.")
                    break
            try:
                size = _send_clip(site, tools, root, m, to_upload[path], check)
            except RuntimeError as e:           # une vidéo abîmée n'empêche pas les autres
                say(f"{m['id']} : copie impossible ({str(e)[-300:]})")
                failed += 1
                continue
            site.post("/sync/clip", {"path": path, "bytes": size})
            online[m["id"]] = path
            used += size
            sent["clips"] += 1
    finally:
        if sent["clips"]:                       # arrêté en route : ce qui est en ligne se montre déjà
            _publish(site, builder, online, waiting["stars_last"], lambda: None)
    if failed:
        say(f"{failed} moment(s) pas en ligne : leur copie n'a pas pu se faire.")
    return sent


def _publish(site: Site, builder: Builder, online: dict[str, str], stars_last: int, check: Callable[[], None]) -> int:
    doc = builder.document(online)
    missing = site.post("/sync/plan", {"publication": doc})["files"]
    for sha in missing:
        check()
        site.put_file(sha, builder.contents[sha])
    site.post("/sync/publish", {"publication": doc, "stars_last": stars_last})
    return len(missing)


def _make_room(site: Site, builder: Builder, online: dict[str, str], waiting: dict, limit: int,
               check: Callable[[], None]) -> int | None:
    """Fait effacer les copies qui ne servent plus, jusqu'à ce qu'il n'y ait pas plus de `limit` octets en ligne. Rend
    ce qui y reste, None si c'est encore trop."""
    for _ in range(2):                          # la publication d'avant garde ses copies : deux fois, c'est la même
        _publish(site, builder, online, waiting["stars_last"], check)
    end = time.monotonic() + ROOM_WAIT_S
    while (used := site.post("/sync/plan", {"publication": EMPTY})["used_bytes"]) > limit:
        if time.monotonic() > end:
            return None
        check()
        time.sleep(1)
    return used


def _send_clip(site: Site, tools: Outils, root: Path, moment: dict, url: str, check: Callable[[], None]) -> int:
    video, target = moment["video"], root / CACHE_DIR / "clip.tmp"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        clips.encode(tools, root / video["path"], video["start_s"], video["end_s"], target, check)
        return site.upload(url, target, check)
    finally:
        target.unlink(missing_ok=True)


# ---------------------------------------------------------------- quand
def sim_open() -> bool:
    if sys.platform != "win32":
        return False
    from ..fermeture import sim_ouvert
    return sim_ouvert()


def configured() -> Site | None:
    """La page réglée sur ce PC, ou None : rien à envoyer nulle part."""
    c = config().distance
    return Site(c.adresse, c.jeton) if c.adresse and c.jeton else None


def must_stop() -> bool:
    return sim_open() or stop_asked()


def _leave_in_time() -> None:
    """Le filet : prévenu depuis `STOP_LIMIT_S` et toujours là (un réseau qui ne répond plus), le programme sort. Rien à
    ranger : la page garde ce qu'elle a reçu, et le prochain envoi reprend là."""
    def loop():
        asked = None
        while True:
            time.sleep(1)
            asked = (asked or time.monotonic()) if must_stop() else None
            if asked and time.monotonic() - asked > STOP_LIMIT_S:
                os._exit(3)
    threading.Thread(target=loop, name="leave-in-time", daemon=True).start()


def signature(root: Path) -> tuple:
    """Ce dont dépend la page web : elle change quand il y a quelque chose à envoyer."""
    paths = [root / "courses" / "index.json", root / "favorites.json", *sorted((root / "semaines").glob("*/semaine.json"))]
    return tuple(p.stat().st_mtime_ns if p.is_file() else None for p in paths)


def command(*options: str) -> list[str]:
    return [sys.executable, "-m", "iretro.remote.sync", *options]


def watch(every_s: float = WATCH_EVERY_S) -> threading.Thread:
    """Tant que l'appli est ouverte : un envoi, dans son propre processus, dès que quelque chose a changé."""
    def launch(cmd: list[str]) -> int:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        return subprocess.run(cmd, cwd=REPO_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=flags).returncode

    def loop():
        seen, tried, sent = None, float("-inf"), False
        while True:
            try:
                if configured():
                    now, waited = signature(config().sorties), time.monotonic() - tried > RETRY_S
                    if waited or (sent and now != seen):      # refusé (iRacing ouvert, pas de réseau) : on n'insiste pas
                        tried, sent = time.monotonic(), launch(command()) == 0
                        seen = now
            except (OSError, ErreurConfig, SyncError):
                traceback.print_exc()
            time.sleep(every_s)

    t = threading.Thread(target=loop, name="remote-sync", daemon=True)
    t.start()
    return t


def link(address: str) -> int:
    """Relie ce PC à la page : l'adresse et le jeton sont essayés avant d'être enregistrés."""
    token = getpass.getpass("Jeton du PC (ne s'affiche pas) : ").strip()
    try:
        Site(address, token).post("/sync/plan", {"publication": EMPTY})
        write_setting("distance", "adresse", address)
        write_setting("distance", "jeton", token)
    except (SyncError, ErreurConfig) as e:
        print(f"Rien n'est enregistré : {e}", file=sys.stderr)
        return 1
    print("PC relié à la page.")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Envoyer les données et Mes moments vers la page web privée.")
    p.add_argument("--regler", metavar="ADRESSE", help="relier ce PC à la page à cette adresse")
    p.add_argument("--lot", action="store_true", help="appelé par l'analyse de nuit : son verrou est normal")
    a = p.parse_args(argv)
    if a.regler:
        return link(a.regler)
    root = config().sorties
    say = _journal(root)
    try:
        site = configured()
        if site is None:
            say("Pas de page web réglée ([distance] de config.toml).")
            return 0
        with only_one() as alone:
            # Pendant une analyse ou un déplacement du dossier des données (même verrou), les fichiers bougent.
            if not alone or must_stop() or (not a.lot and batch_state.read_lock(root / "lot")):
                return 3
            from ..common import lower_priority
            lower_priority()
            sent = run(root, site, trouver_outils(None, "auto", False), stop=must_stop, say=say)
    except Stopped:
        say("Arrêté en route (iRacing s'ouvre, ou l'appli a besoin des fichiers) : la suite partira plus tard.")
        return 3
    except (SyncError, FormatError, ErreurConfig, OSError, SystemExit) as e:      # SystemExit : ffmpeg introuvable
        say(f"Envoi impossible : {e}")
        return 1
    say(f"Page à jour : {sent['files']} fichier(s), {sent['clips']} vidéo(s), {sent['stars']} étoile(s) reprise(s).")
    return 0


def _journal(root: Path) -> Callable[[str], None]:
    """Chaque message à l'écran et dans iRacingRetro/logs/distance.log, qui repart de zéro au-delà de 1 Mo."""
    path = Path(root) / "logs" / "distance.log"

    def say(message: str) -> None:
        try:
            print(message, flush=True)
        except (OSError, ValueError, AttributeError):
            pass                 # lancé sans console
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            mode = "w" if path.is_file() and path.stat().st_size > 1 << 20 else "a"
            with path.open(mode, encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
        except OSError:
            pass
    return say


if __name__ == "__main__":
    _leave_in_time()
    raise SystemExit(main())
