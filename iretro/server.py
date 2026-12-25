"""Serveur local de l'appli : il lit iRacingRetro/ et répond à l'interface (Electron ou navigateur).

    python -m iretro.server              sert l'appli sur http://127.0.0.1:<port> (réglage [appli] port)
    python -m iretro.server --port 8800  un autre port, le temps d'un essai

La fenêtre de l'appli installée le lance avec `--port-libre --pret-json --parent <pid> --journal` :
elle lit la ligne JSON qui donne le port, et il s'arrête de lui-même si la fenêtre disparaît
(docs/installation.md).

Il n'écoute que sur la machine elle-même (127.0.0.1), n'ouvre aucune fenêtre et ne modifie aucun
fichier de données : seules les pages Analyses et Réglages lui font lancer l'analyse, écrire les
réglages, déplacer ou supprimer les données, et la page Mes moments garder mes préférés. Il lit les données par `iretro.formats`, sert les vidéos (avec la lecture par morceaux
qui permet d'avancer dans une vidéo) et, si l'interface est construite (`app/dist/`), l'interface
elle-même. Contrat des réponses : docs/api.md.

    GET /api/races            la liste des courses (courses/index.json)
    GET /api/races/<id>       la vue « Une course » (iretro.race_view)
    GET /api/analyses         la vue « Analyses » (iretro.analyses_view)
    POST /api/analyses/run    lance l'analyse de ce qui attend (ou d'une course) ; /stop : l'arrête ; /settings : règle celle de chaque nuit ;
                              /reset : supprime toutes les données de l'appli
    GET /api/settings         la vue « Réglages » (iretro.settings_view) ; POST : change un réglage
    POST /api/settings/move   déplace le dossier des données (iretro.data_move) ; /check : le vérifie sans rien
                              changer ; /cancel : l'annule
    GET /api/background       ce que montre l'icône près de l'horloge (iretro.background_view)
    GET /api/pc-check         ce qu'il faut sur le PC pour analyser (iretro.pc_view)
    POST /api/pc-check/telemetry  active l'enregistrement de la télémétrie d'iRacing
    GET /api/weeks            la liste des semaines (iretro.week_view)
    GET /api/weeks/<clé>      la vue « La semaine » : le bilan de la semaine et le tracé du circuit
    GET /api/moments          mes plus belles actions de toutes les courses (iretro.moments_view)
    POST /api/moments/favorite  pose ou retire l'étoile d'un moment
    POST /api/moments/share     copie l'extrait d'un moment, prêt à coller dans Discord (iretro.share)
    GET /media/<chemin>       une vidéo, chemin relatif à iRacingRetro/
    GET /…                    l'interface (app/dist/)

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import mimetypes
import re
import sys
import threading
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import (analyses_actions, analyses_view, background_view, batch_state, data_move, moments_view, pc_view, race_view,
               settings_view, share, week_view)
from .config import REPO_DIR, ErreurConfig, config
from .formats import INDEX, FormatError, dumps
from .remote import sync as remote_sync
from .remote.one_send import stop_running
from .version import app_version, code_version

APP_DIST = REPO_DIR / "app" / "dist"
WEEK_KEY = re.compile(r"^[\w.\-]+$")
CHUNK = 1 << 20
MEDIA_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska", ".mov": "video/quicktime"}


def race_list(root: Path) -> dict:
    """courses/index.json, écrit par l'extraction ; une liste vide si elle n'a jamais tourné."""
    index = INDEX.read(root / "courses")
    return index if index is not None else {"format": INDEX.name, "version": INDEX.version, "courses": []}


LOOPBACK = re.compile(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$")
MAX_BODY = 4096


def _replay_files(root: Path) -> list[tuple[str, float]]:
    """Les replays d'iRacing : (nom de course, date de modification) ; vide si le dossier n'existe pas (Linux)."""
    from .launch_replay import list_replays
    named = batch_state.identify(list_replays(), batch_state.load_state(root / "lot"), root)
    return [(name, f.stat().st_mtime) for name, f in named.items()]


class _Cache:
    """Vues déjà calculées, refaites si un fichier de la course a changé (nouvelle extraction)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, tuple[tuple, bytes]] = {}

    def get(self, folder: Path, root: Path) -> bytes:
        key = tuple(sorted((p.name, p.stat().st_mtime_ns) for p in folder.iterdir() if p.is_file()))
        with self._lock:
            hit = self._items.get(folder.name)
            if hit and hit[0] == key:
                return hit[1]
        body = gzip.compress(dumps(race_view.build(folder, root), compact=True), compresslevel=5)
        with self._lock:
            self._items[folder.name] = (key, body)
        return body


class Handler(BaseHTTPRequestHandler):
    server_version = "iretro"
    protocol_version = "HTTP/1.1"  # connexions gardées ouvertes : le lecteur vidéo demande beaucoup de morceaux
    root: Path = Path(".")
    mover: data_move.Mover = data_move.Mover()   # remplacé par make_server, un par serveur
    dist: Path = APP_DIST
    cache = _Cache()
    _answered = False   # la réponse à la demande en cours a commencé
    # Ce que la page Analyses utilise ; remplacés par les tests pour ne rien lancer.
    list_replays = None   # None : ceux du dossier d'iRacing (_replay_files)
    spawn = staticmethod(analyses_actions.spawn)
    apply_schedule = None
    runnable = None   # None : seul Windows lance une analyse
    sim_open = None   # None : iRacing est-il ouvert ? (analyses_actions.iracing_open)

    def _replays(self) -> list[tuple[str, float]]:
        return self.list_replays() if self.list_replays else _replay_files(self.root)

    def log_message(self, format, *args):  # noqa: A002 - signature imposée
        pass  # pas de bruit dans la console à chaque vidéo demandée

    # ---------------------------------------------------------------- réponses
    def _headers(self, status: int, content_type: str, length: int, extra: dict | None = None):
        self._answered = True
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, obj, status: int = 200):
        body = dumps(obj, compact=True)
        self._headers(status, "application/json; charset=utf-8", len(body), {"Cache-Control": "no-store"})
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status: int, message: str):
        self._json({"error": message}, status)

    def _unexpected(self):
        """Une erreur que rien n'a prévue (données d'une course abîmées, par exemple) : le détail va au journal
        et l'appli reçoit une réponse. Sans elle, la connexion se couperait et l'appli croirait le serveur arrêté."""
        try:
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {self.command} {self.path}", file=sys.stderr)
            traceback.print_exc()
        except (OSError, ValueError):   # le journal est sur le disque des données : plein ou débranché, on répond quand même
            pass
        if self._answered:   # réponse déjà commencée (une vidéo) : la couper, sans en écrire une autre dedans
            self.close_connection = True
            return
        message = "L'action a échoué." if self.command == "POST" else "Données illisibles."
        body = dumps({"error": message}, compact=True)
        try:   # « close » annoncé : l'appli ne réutilise pas une connexion dont la demande n'a peut-être pas été lue en entier
            self._headers(500, "application/json; charset=utf-8", len(body), {"Cache-Control": "no-store", "Connection": "close"})
            if self.command != "HEAD":
                self.wfile.write(body)
        except ConnectionError:
            pass

    # ---------------------------------------------------------------- routes
    def do_HEAD(self):  # noqa: N802
        self.do_GET()

    def do_GET(self):  # noqa: N802
        self._answered = False   # la connexion gardée ouverte resert pour plusieurs demandes
        path = unquote(urlsplit(self.path).path)
        if not self._local_host():
            return self._error(403, "adresse refusée")
        try:
            if path == "/api/races":
                return self._json(race_list(self.root))
            if path.startswith("/api/races/"):
                return self._race(path.removeprefix("/api/races/"))
            if path == "/api/analyses":
                try:
                    view = self._analyses()
                except (OSError, FormatError) as e:   # état du lot inaccessible un instant, ou d'un outil plus récent
                    return self._error(503, f"État des analyses illisible : {e}")
                return self._json(view)
            if path == "/api/settings":
                try:
                    view = self._settings_view()
                except (OSError, ErreurConfig) as e:   # config.toml mal écrit à la main, disque absent
                    return self._error(503, f"Réglages illisibles : {e}")
                return self._json(view)
            if path == "/api/background":
                try:
                    view = background_view.build(self.root, replays=self._replays, sim_open=self.sim_open or analyses_actions.iracing_open,
                                                 moving=self.mover.active, can_run=self._can_run())
                except (OSError, FormatError) as e:
                    return self._error(503, f"État des analyses illisible : {e}")
                return self._json(view)
            if path == "/api/pc-check":
                try:
                    return self._json(pc_view.build())
                except (OSError, ErreurConfig) as e:
                    return self._error(503, f"Réglages illisibles : {e}")
            if path == "/api/moments":
                try:
                    view = moments_view.build(self.root)
                except (OSError, FormatError) as e:   # favorites.json illisible ou d'un outil plus récent
                    return self._error(503, f"Préférés illisibles : {e}")
                return self._json(view)
            if path == "/api/weeks":
                return self._json(week_view.listing(self.root))
            if path.startswith("/api/weeks/"):
                return self._week(path.removeprefix("/api/weeks/"))
            if path.startswith("/media/"):
                return self._media(path.removeprefix("/media/"))
            if path.startswith("/api/"):
                return self._error(404, "adresse inconnue")
            return self._static(path)
        except ConnectionError:
            pass  # le lecteur vidéo a coupé la connexion (on a avancé dans la vidéo) : normal
        except Exception:
            self._unexpected()

    # L'interface est servie par le serveur lui-même (ou relayée par Vite en développement) : aucune
    # autre page n'a à le lire. Pas d'en-tête CORS, donc un site ouvert dans un navigateur ne peut
    # lire aucune réponse ; et l'adresse demandée doit être la machine elle-même (contre le
    # « DNS rebinding », où un site se fait passer pour 127.0.0.1).
    def _local_host(self) -> bool:
        return (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    # Les actions viennent de la page de l'appli, jamais d'un autre site : origine locale, contenu
    # JSON, adresse de la machine elle-même.
    def _allowed(self) -> bool:
        origin = self.headers.get("Origin")
        return self._local_host() and (origin is None or bool(LOOPBACK.match(origin)))

    def do_OPTIONS(self):  # noqa: N802
        if not self._allowed():
            return self._error(403, "origine refusée")
        self._headers(204, "text/plain", 0, {"Access-Control-Allow-Methods": "GET, POST",
                                             "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600"})

    def do_POST(self):  # noqa: N802
        self._answered = False
        path = unquote(urlsplit(self.path).path)
        try:
            if not self._allowed() or "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._error(403, "action refusée : elle ne vient pas de l'appli")
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self._error(413, "demande trop longue")
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._error(400, "demande illisible")
            if not isinstance(body, dict):
                return self._error(400, "demande illisible")
            if path == "/api/settings/move/cancel":
                self.mover.cancel()
                return self._json(self._settings_view())
            if self.mover.active:
                return self._error(409, "Tes données sont en cours de déplacement.")
            try:
                if path == "/api/analyses/run":
                    return self._json(analyses_actions.run(self.root, body, replays=self._replays(), spawn=self.spawn,
                                                           runnable=self.runnable, sim_open=self.sim_open))
                if path == "/api/analyses/stop":
                    return self._json(analyses_actions.stop(self.root))
                if path == "/api/analyses/reset":
                    return self._json(analyses_actions.reset(self.root, body))
                if path == "/api/analyses/settings":
                    analyses_actions.save_settings(self.root, body, apply_schedule=self.apply_schedule, runnable=self.runnable)
                    return self._json(self._analyses())
                if path == "/api/remote/stop":
                    return self._json({"stopped": stop_running()})
                if path == "/api/moments/favorite":
                    try:
                        return self._json(moments_view.set_favorite(self.root, body))
                    except LookupError:
                        return self._error(404, "Ce moment n'existe plus : recharge la page.")
                    except FormatError as e:
                        return self._error(503, f"Préférés illisibles : {e}")
                    except ValueError as e:
                        return self._error(422, str(e))
                    except OSError as e:
                        return self._error(503, f"Préférés illisibles : {e}")
                if path == "/api/moments/share":
                    try:
                        return self._json(share.share(self.root, body))
                    except LookupError:
                        return self._error(404, "Ce moment n'existe plus : recharge la page.")
                    except share.ShareError as e:
                        return self._error(503, str(e))
                if path == "/api/pc-check/telemetry":
                    pc_view.enable_telemetry(self.root, sim_open=self.sim_open or analyses_actions.iracing_open)
                    return self._json(pc_view.build())
                if path == "/api/settings":
                    settings_view.save(self.root, body)
                    return self._json(self._settings_view())
                if path == "/api/settings/move/check":
                    plan = self.mover.plan(self.root, str(body.get("folder") or ""))
                    return self._json({"target": str(plan.target), "size_gb": round(plan.size_bytes / 1e9, 1), "same_disk": plan.same_disk})
                if path == "/api/settings/move":
                    if settings_view.data_locked(config(), self.root):
                        raise data_move.MoveError("Ce dossier est imposé au lancement de l'appli.")
                    self.mover.start(self.root, str(body.get("folder") or ""))
                    return self._json(self._settings_view())
            except analyses_actions.ActionError as e:
                return self._error(e.status, str(e))
            except (settings_view.SettingError, data_move.MoveError) as e:
                return self._error(422, str(e))
            return self._error(404, "adresse inconnue")
        except ErreurConfig as e:
            return self._error(422, f"Réglages illisibles : {e}")
        except ConnectionError:
            pass
        except Exception:
            self._unexpected()

    def _analyses(self) -> dict:
        return analyses_view.build(self.root, replays=self._replays(), moving=self.mover.active,
                                   can_run=self._can_run())

    def _can_run(self) -> bool:
        return analyses_actions.can_run() if self.runnable is None else self.runnable

    def _settings_view(self) -> dict:
        return settings_view.build(self.root, self.mover.state(), self.mover.error)

    def _race_folder(self, race_id: str) -> Path | None:
        """Le dossier d'une course, qui porte le nom de son replay : tout nom de dossier convient, comme
        « spa (2) ». Il doit être directement dans courses/ : pas de chemin qui en sorte."""
        courses = self.root / "courses"
        try:
            return next((f for f in courses.iterdir() if f.name == race_id and f.is_dir()), None)
        except OSError:
            return None

    def _race(self, race_id: str):
        folder = self._race_folder(race_id)
        if folder is None:
            return self._error(404, f"course inconnue : {race_id}")
        try:
            body = self.cache.get(folder, self.root)
        except FileNotFoundError:
            return self._error(404, f"données de la course absentes : {race_id}")
        except FormatError as e:
            return self._error(422, str(e))
        accepts_gzip = "gzip" in (self.headers.get("Accept-Encoding") or "")
        if not accepts_gzip:
            body = gzip.decompress(body)
        extra = {"Cache-Control": "no-store", **({"Content-Encoding": "gzip"} if accepts_gzip else {})}
        self._headers(200, "application/json; charset=utf-8", len(body), extra)
        if self.command != "HEAD":
            self.wfile.write(body)

    def _week(self, key: str):
        if not WEEK_KEY.match(key):
            return self._error(404, f"semaine inconnue : {key}")
        try:
            view = week_view.build(self.root, key)
        except FormatError as e:
            return self._error(422, str(e))
        if view is None:
            return self._error(404, f"semaine inconnue : {key}")
        self._json(view)

    def _inside(self, base: Path, rel: str) -> Path | None:
        try:
            target = (base / rel).resolve()
            target.relative_to(base.resolve())
        except (ValueError, OSError):
            return None
        return target if target.is_file() else None

    def _media(self, rel: str):
        target = self._inside(self.root, rel)
        if target is None or target.suffix.lower() not in MEDIA_TYPES:
            return self._error(404, "vidéo introuvable")
        self._file(target, MEDIA_TYPES[target.suffix.lower()])

    def _static(self, path: str):
        if not (self.dist / "index.html").is_file():
            return self._error(404, "interface non construite : lancer « npm run build » dans app/")
        target = self._inside(self.dist, path.lstrip("/")) or (self.dist / "index.html")
        self._file(target, mimetypes.guess_type(target.name)[0] or "application/octet-stream")

    def _file(self, target: Path, content_type: str):
        """Fichier entier, ou le morceau demandé (en-tête Range) : c'est ce qui permet au lecteur
        vidéo d'avancer directement à un instant sans tout télécharger."""
        size = target.stat().st_size
        start, end, status = 0, size - 1, 200
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                self._headers(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, content_type, 0,
                              {"Content-Range": f"bytes */{size}"})
                return
            status = 206
        extra = {"Accept-Ranges": "bytes"}
        if status == 206:
            extra["Content-Range"] = f"bytes {start}-{end}/{size}"
        self._headers(status, content_type, end - start + 1, extra)
        if self.command == "HEAD":
            return
        with open(target, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(CHUNK, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)


class LocalServer(ThreadingHTTPServer):
    # Sous Windows, SO_REUSEADDR laisse un second programme écouter sur un port déjà pris (les deux
    # se le partagent sans erreur) : on ne le pose pas, pour qu'un port pris soit refusé.
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request, client_address) -> None:
        # La fenêtre coupe une lecture de vidéo dès qu'on saute ailleurs ou qu'on change de page : la
        # connexion abandonnée n'est pas une erreur du serveur et n'a rien à faire dans son journal.
        if isinstance(sys.exc_info()[1], (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def make_server(root: Path, port: int, dist: Path = APP_DIST, **actions) -> ThreadingHTTPServer:
    """Serveur prêt à tourner (port 0 : un port libre, pour les tests).
    `actions` remplace ce que fait la page Analyses (list_replays, spawn, apply_schedule, runnable, sim_open)."""
    handler = type("BoundHandler", (Handler,), {"root": Path(root), "dist": Path(dist), "cache": _Cache(),
                                                **{k: staticmethod(v) if callable(v) else v for k, v in actions.items()}})
    server = LocalServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    server.journal = None    # posé par main (--journal)

    # Le déplacement du dossier des données : le journal, qui y vit, est fermé puis rouvert à sa place.
    def release() -> None:
        if server.journal is not None:
            sys.stdout = sys.stderr = io.StringIO()
            server.journal.close()

    def attach(folder: Path) -> None:
        handler.root = Path(folder)
        if server.journal is not None:
            server.journal = sys.stdout = sys.stderr = open_journal(folder)

    handler.mover = data_move.Mover(release, attach)
    return server


def bind(root: Path, port: int, fallback: bool = False, **actions) -> ThreadingHTTPServer:
    """Le serveur sur `port` ; s'il est pris et que `fallback` est vrai, sur un port libre."""
    try:
        return make_server(root, port, **actions)
    except OSError:
        if not fallback:
            raise
        return make_server(root, 0, **actions)


def parent_watcher(pid: int, interval_s: float = 2.0):
    """Une fonction qui rend la main quand le processus `pid` se termine. Sous Windows, un handle
    ouvert tout de suite et attendu : tant qu'il est ouvert, Windows ne redonne pas ce numéro à un
    autre processus (un simple test du numéro croirait la fenêtre encore là). Ailleurs, le signal 0."""
    if sys.platform == "win32":
        import ctypes
        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return lambda: None                           # déjà terminé
        def wait():
            try:
                k32.WaitForSingleObject(handle, 0xFFFFFFFF)  # INFINITE
            finally:
                k32.CloseHandle(handle)
        return wait
    from .filet import pid_vivant

    def poll():
        while pid_vivant(pid):
            time.sleep(interval_s)
    return poll


def watch_parent(server: ThreadingHTTPServer, pid: int, wait=None) -> threading.Thread:
    """Arrête le serveur dès que le processus `pid` (la fenêtre de l'appli) n'existe plus : rien ne
    reste en arrière-plan si la fenêtre plante ou est tuée sans avoir pu l'arrêter."""
    wait = wait or parent_watcher(pid)

    def run():
        wait()
        server.shutdown()

    t = threading.Thread(target=run, name="parent", daemon=True)
    t.start()
    return t


def remove_leftover_screen(root: Path) -> threading.Thread:
    """Au lancement de l'appli : retire l'écran virtuel qu'une ancienne version laissait en permanence. À part,
    pour ne pas retarder l'appli. Jamais pendant un lot : une ancienne version filme sans le noter ailleurs."""
    def run():
        try:
            if batch_state.read_lock(root / "lot") is None:
                from .ecran_capture import retirer_reste
                retirer_reste()
        except Exception:  # noqa: BLE001  (l'appli marche sans : dit dans le journal, réessayé au lancement suivant)
            traceback.print_exc()

    t = threading.Thread(target=run, name="leftover-screen", daemon=True)
    t.start()
    return t


def ready_line(server: ThreadingHTTPServer) -> str:
    """La ligne JSON écrite sur la sortie standard quand le serveur écoute (lue par la fenêtre de l'appli)."""
    port = server.server_address[1]
    return json.dumps({"ready": True, "port": port, "url": f"http://127.0.0.1:{port}/", "version": app_version()})


JOURNAL_MAX = 5 << 20


def open_journal(root: Path):
    """iRacingRetro/logs/serveur.log, en ajout ; l'ancien passe en serveur.1.log au-delà de 5 Mo."""
    f = Path(root) / "logs" / "serveur.log"
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        if f.stat().st_size > JOURNAL_MAX:
            f.replace(f.with_name("serveur.1.log"))
    except OSError:
        pass
    return open(f, "a", encoding="utf-8", buffering=1)


def main(argv=None) -> int:
    data_move.recover(say=lambda message: print(message, file=sys.stderr))   # avant de lire le dossier des données
    cfg = config()
    p = argparse.ArgumentParser(description="Serveur local de l'appli : données et vidéos de iRacingRetro/.")
    p.add_argument("--port", type=int, default=cfg.appli.port, help=f"port d'écoute (défaut : {cfg.appli.port})")
    p.add_argument("--dossier", type=Path, default=cfg.sorties, help="dossier iRacingRetro/ à servir")
    # Options de la fenêtre de l'appli (app/electron), qui démarre et arrête le serveur :
    p.add_argument("--port-libre", action="store_true", help="si le port est pris, en prendre un libre")
    p.add_argument("--pret-json", action="store_true", help="écrire une ligne JSON {ready, port, url} une fois à l'écoute")
    p.add_argument("--parent", type=int, default=None, help="s'arrêter quand ce processus n'existe plus")
    p.add_argument("--journal", action="store_true", help="messages dans iRacingRetro/logs/serveur.log (après la ligne prête)")
    a = p.parse_args(argv)
    try:
        server = bind(a.dossier, a.port, fallback=a.port_libre)
    except OSError as e:
        print(f"Impossible d'écouter sur le port {a.port} : {e}", file=sys.stderr)
        return 1
    if a.pret_json:
        print(ready_line(server), flush=True)
    if a.journal:
        server.journal = sys.stdout = sys.stderr = open_journal(a.dossier)
        print(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} serveur démarré, version {app_version() or code_version()}")
    if a.parent:
        watch_parent(server, a.parent)
        remove_leftover_screen(a.dossier)
        remote_sync.watch()
    print(f"Appli : http://127.0.0.1:{server.server_address[1]}  (données : {a.dossier}). Ctrl+C pour arrêter.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if a.journal:
            print(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} serveur arrêté")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
