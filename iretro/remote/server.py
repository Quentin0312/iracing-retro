"""Serveur du VPS : la page web privée, ses données, et l'aiguillage des vidéos.

    python -m iretro.remote.server --dossier /var/lib/iretro --port 8787

Il écoute sur 127.0.0.1, derrière un proxy HTTPS (Caddy ou nginx, installer/vps/). Contrat : docs/acces-distance.md.

    GET  /api/session            {"signed_in": …} ; POST {"password": …} : cet appareil entre, pour de bon
    GET  /api/races, /api/races/<id>, /api/weeks, /api/weeks/<clé>, /api/moments   les réponses publiées par le PC
    POST /api/moments/favorite   une étoile, reprise par le PC à son prochain envoi
    GET  /media/moments/…        redirige vers le stockage en ligne ; toute autre vidéo se lit sur le PC (`pc`)
    /api/pc, /device/…           l'allumage du PC (`pc.route`)
    /sync/…                      ce que le PC envoie, avec son jeton
    GET  /…                      l'interface, publiée par le PC : elle ne contient rien de personnel

Tout le reste demande un appareil connecté. Bibliothèque standard seulement.
"""
from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
import time
import traceback
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Protocol
from urllib.parse import unquote, urlsplit

from ..formats import dumps
from .access import BROWSER, SESSION_S, Access, Throttle
from .admin import load_storage
from .store import CLIP_PREFIX, MAX_FILE, Store, StoreError

COOKIE = "iretro"
MAX_BODY = 4096                 # une demande de la page
MAX_MANIFEST = 8 << 20
PC_ROUTES = ("/api/pc", "/api/pc/wake", "/api/pc/watching")


class PcLink(Protocol):
    """Ce que fournit l'allumage du PC (`iretro.remote_pc`) : ses adresses, et les vidéos lues sur le PC."""

    def route(self, request: BaseHTTPRequestHandler, method: str, path: str) -> bool: ...

    def media(self, request: BaseHTTPRequestHandler, path: str) -> None: ...


def device_name(user_agent: str) -> str:
    """« Firefox sur Android » : de quoi reconnaître un appareil dans la liste."""
    systems = {"Android": "Android", "iPhone": "iPhone", "iPad": "iPad", "Windows": "Windows", "Mac OS": "Mac", "Linux": "Linux"}
    browsers = {"Firefox/": "Firefox", "Edg/": "Edge", "SamsungBrowser/": "Samsung Internet", "Chrome/": "Chrome", "Safari/": "Safari"}
    system = next((v for k, v in systems.items() if k in user_agent), "appareil inconnu")
    browser = next((v for k, v in browsers.items() if k in user_agent), "Navigateur")
    return f"{browser} sur {system}"


class Handler(BaseHTTPRequestHandler):
    server_version = "iretro"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 120                # une connexion muette ne garde pas un fil pour toujours ; l'attente longue du PC dure 50 s
    store: Store
    access: Access
    throttle: Throttle
    pc: PcLink | None = None
    secure = True                # cookie réservé à HTTPS ; faux seulement pour un essai en local
    _answered = False

    def log_message(self, format, *args):  # noqa: A002 - signature imposée
        pass                     # ni adresses ni pages vues dans un journal

    # ---------------------------------------------------------------- réponses
    def _send(self, status: int, content_type: str, body: bytes, extra: dict | None = None) -> None:
        self._answered = True
        self.send_response(status)
        media = f" {self.store.bucket.endpoint}" if self.store.bucket else ""
        headers = {
            "Content-Type": content_type, "Content-Length": str(len(body)), "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                       f"font-src 'self' data:; media-src 'self'{media}; object-src 'none'; base-uri 'none'; "
                                       "form-action 'self'; frame-ancestors 'none'",
            "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex, nofollow",
            **(extra or {}),
        }
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, doc: object, status: int = 200, extra: dict | None = None) -> None:
        self._send(status, "application/json; charset=utf-8", dumps(doc, compact=True), extra)

    def _error(self, status: int, message: str) -> None:
        """Une demande refusée avant d'avoir été lue ferme la connexion : son corps y traînerait encore."""
        self.close_connection = self.close_connection or self.command in ("POST", "PUT")
        self._json({"error": message}, status, {"Connection": "close"} if self.close_connection else None)

    def _body(self, limit: int) -> bytes | None:
        """Le corps de la demande ; None, et la réponse est faite, s'il est trop long ou sans longueur."""
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            self._error(411, "longueur attendue")
            return None
        if not 0 <= length <= limit:
            self._error(413, "demande trop longue")
            return None
        return self.rfile.read(length)

    def _json_body(self, limit: int = MAX_BODY) -> dict | None:
        body = self._body(limit)
        if body is None:
            return None
        try:
            doc = json.loads(body or b"{}")
        except ValueError:
            doc = None
        if not isinstance(doc, dict):
            self._error(400, "demande illisible")
            return None
        return doc

    # ---------------------------------------------------------------- qui demande
    def _address(self) -> str:
        """L'adresse du visiteur, donnée par le proxy (le dernier ajout : le reste, le visiteur l'écrit lui-même)."""
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[-1].strip()

    def _cookie(self) -> str | None:
        try:
            found = SimpleCookie(self.headers.get("Cookie") or "").get(COOKIE)
        except CookieError:
            return None
        return found.value if found else None

    def _bearer(self) -> str | None:
        kind, _, token = (self.headers.get("Authorization") or "").partition(" ")
        return token.strip() if kind.lower() == "bearer" else None

    def _signed_in(self) -> bool:
        return self.access.device(self._cookie(), BROWSER) is not None

    def _same_site(self) -> bool:
        """Une action vient de la page elle-même, jamais d'un autre site : même origine, contenu JSON."""
        origin = self.headers.get("Origin")
        return ((origin is None or urlsplit(origin).netloc == self.headers.get("Host"))
                and (self.headers.get("Content-Type") or "").startswith("application/json"))

    # ---------------------------------------------------------------- routes
    def do_GET(self):  # noqa: N802
        self._handle(self._get)

    def do_HEAD(self):  # noqa: N802
        self._handle(self._get)

    def do_POST(self):  # noqa: N802
        self._handle(self._post)

    def do_PUT(self):  # noqa: N802
        self._handle(self._put)

    def _handle(self, answer) -> None:
        self._answered = False
        path = unquote(urlsplit(self.path).path)
        try:
            if path.startswith("/device/"):      # l'ESP32 et le PC : leur jeton est contrôlé par `pc`
                if not (self.pc and self.pc.route(self, self.command, path)):
                    self._error(404, "adresse inconnue")
                return
            answer(path)
        except (ConnectionError, TimeoutError):
            self.close_connection = True         # le lecteur a sauté ailleurs dans la vidéo : normal
        except Exception:  # noqa: BLE001  (une demande qui échoue ne doit pas arrêter le service)
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {self.command}", file=sys.stderr)
            traceback.print_exc()
            self.close_connection = True
            if not self._answered:
                self._error(500, "La page a eu un problème.")

    def _get(self, path: str) -> None:
        if path == "/api/session":
            token = self._cookie() if self._signed_in() else None
            # Chaque visite repousse la fin du cookie : l'appareil ne redemande jamais le mot de passe.
            return self._json({"signed_in": token is not None}, extra=self._set_cookie(token) if token else None)
        if path.startswith(("/api/", "/media/")) and not self._signed_in():
            return self._error(401, "Appareil pas connecté.")
        if path in PC_ROUTES:
            return self._pc_route(path)
        if path.startswith("/media/"):
            return self._media(path.removeprefix("/media/"))
        if path.startswith("/api/"):
            return self._published(path[1:], missing="Pas encore envoyé par le PC.")
        return self._interface(path.lstrip("/"))

    def _post(self, path: str) -> None:
        if path.startswith("/sync/"):
            return self._sync_post(path)
        if not self._same_site():
            return self._error(403, "action refusée : elle ne vient pas de la page")
        if path == "/api/session":
            return self._sign_in()
        if not self._signed_in():
            return self._error(401, "Appareil pas connecté.")
        if path in PC_ROUTES:
            # Corps lu ici : laissé dans la connexion, il passerait pour le début de la demande suivante.
            return None if self._body(MAX_BODY) is None else self._pc_route(path)
        if path == "/api/moments/favorite":
            body = self._json_body()
            if body is None:
                return None
            try:
                return self._json(self.store.star(body))
            except LookupError:
                return self._error(404, "Ce moment n'existe plus : recharge la page.")
            except StoreError as e:
                return self._error(422, str(e))
        return self._error(404, "adresse inconnue")

    def _pc_route(self, path: str) -> None:
        if not (self.pc and self.pc.route(self, self.command, path)):
            self._error(404, "adresse inconnue")

    # ---------------------------------------------------------------- entrer
    def _set_cookie(self, token: str) -> dict:
        return {"Set-Cookie": f"{COOKIE}={token}; Path=/; Max-Age={SESSION_S}; HttpOnly; SameSite=Strict" + ("; Secure" if self.secure else "")}

    def _sign_in(self) -> None:
        body = self._json_body()
        if body is None:
            return None
        address = self._address()
        if not self.throttle.attempt(address):
            return self._error(429, "Trop d’essais : attends 15 minutes.")
        password = body.get("password")
        if not isinstance(password, str) or not self.access.check_password(password):
            return self._error(401, "Mauvais mot de passe.")
        self.throttle.succeeded(address)
        token = self.access.add(BROWSER, device_name(self.headers.get("User-Agent") or ""))
        return self._json({"signed_in": True}, extra=self._set_cookie(token))

    # ---------------------------------------------------------------- lire
    def _published(self, path: str, missing: str) -> None:
        found = self.store.read(path)
        if found is None:
            return self._error(404, missing)
        data, entry = found
        gzipped = bool(entry.get("gzip"))
        if gzipped and "gzip" not in (self.headers.get("Accept-Encoding") or ""):
            import gzip
            data, gzipped = gzip.decompress(data), False
        # Le contenu d'un nom de fichier de l'interface construite ne change jamais : son nom porte son empreinte.
        extra = {"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else {}
        self._send(200, entry["type"], data, {**extra, **({"Content-Encoding": "gzip"} if gzipped else {}), "Vary": "Accept-Encoding"})

    def _interface(self, path: str) -> None:
        if path.startswith(("api/", "posters/")):
            return self._error(404, "adresse inconnue")
        if self.store.read(path) is None:
            if re.search(r"\.\w+$", path):
                return self._error(404, "fichier inconnu")
            path = "index.html"
        if self.store.read(path) is None:
            return self._send(503, "text/plain; charset=utf-8", "Le PC n’a encore rien envoyé.".encode())
        return self._published(path, missing="fichier inconnu")

    def _media(self, path: str) -> None:
        if path.startswith("posters/"):
            return self._published(path, missing="image introuvable")
        if path.startswith(CLIP_PREFIX):
            url = self.store.clip_url(path)
            if url is None:
                return self._error(404, "vidéo introuvable")
            return self._send(302, "text/plain", b"", {"Location": url})
        if self.pc is None:
            return self._error(503, "Le PC ne répond pas.")
        return self.pc.media(self, path)

    # ---------------------------------------------------------------- ce que le PC envoie
    def _sync_post(self, path: str) -> None:
        if self.access.device(self._bearer(), "pc") is None:
            return self._error(401, "jeton refusé")
        body = self._json_body(MAX_MANIFEST)
        if body is None:
            return None
        try:
            if path == "/sync/plan":
                return self._json(self.store.plan(body.get("publication")))
            if path == "/sync/clip":
                self.store.clip_uploaded(body.get("path"), body.get("bytes"))
                return self._json({})
            if path == "/sync/stars":
                self.store.stars_taken(body.get("last"))
                return self._json({})
            if path == "/sync/publish":
                return self._json(self.store.publish(body.get("publication"), body.get("stars_last")))
        except StoreError as e:
            return self._error(422, str(e))
        return self._error(404, "adresse inconnue")

    def _put(self, path: str) -> None:
        if self.access.device(self._bearer(), "pc") is None:
            return self._error(401, "jeton refusé")
        if not path.startswith("/sync/files/"):
            return self._error(404, "adresse inconnue")
        body = self._body(MAX_FILE)
        if body is None:
            return None
        try:
            self.store.put_file(path.removeprefix("/sync/files/"), body)
        except StoreError as e:
            return self._error(422, str(e))
        return self._json({})


class RemoteServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class _Pc:
    """Le hub de l'allumage du PC, sous la forme attendue ici."""

    def __init__(self, hub, route):
        self.media, self._hub, self._route = hub.media, hub, route

    def route(self, request: BaseHTTPRequestHandler, method: str, path: str) -> bool:
        return self._route(self._hub, request, method, path)


def pc_link(access: Access) -> PcLink | None:
    """L'allumage du PC (`iretro.remote_pc`), ou None tant que cette version du code ne l'a pas."""
    try:
        hub = importlib.import_module("iretro.remote_pc.hub")
    except ModuleNotFoundError:
        return None
    return _Pc(hub.WakeHub(lambda role, token: access.device(token, role) is not None), hub.route)


def make_server(folder: Path, port: int, *, pc: PcLink | None = None, secure: bool = True, storage=None) -> RemoteServer:
    """Serveur prêt à tourner (port 0 : un port libre). `storage` : (seau, place en octets), à défaut storage.json."""
    folder = Path(folder)
    bucket, max_bytes = storage or load_storage(folder)
    access = Access(folder)
    handler = type("BoundHandler", (Handler,), {"store": Store(folder, bucket, max_bytes), "access": access,
                                                "throttle": Throttle(), "pc": pc or pc_link(access), "secure": secure})
    return RemoteServer(("127.0.0.1", port), handler)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Serveur du VPS : la page web privée.")
    p.add_argument("--dossier", type=Path, default=Path("/var/lib/iretro"))
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--essai-local", action="store_true", help="cookie accepté sans HTTPS, pour un essai sur cette machine")
    a = p.parse_args(argv)
    server = make_server(a.dossier, a.port, secure=not a.essai_local)
    print(f"Page web : http://127.0.0.1:{server.server_address[1]}  (dossier : {a.dossier})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
