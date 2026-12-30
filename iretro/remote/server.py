"""Serveur du VPS : la page web privée, ses données et ses images. Les vidéos se lisent sur le PC, à travers lui.

    python -m iretro.remote.server --dossier /var/lib/iretro --port 8787

Il écoute sur 127.0.0.1, derrière un proxy HTTPS (Caddy ou nginx, installer/vps/). Contrat : docs/acces-distance.md.

    GET  /api/session            {"signed_in": …} ; POST {"password": …} : cet appareil entre, pour de bon
    GET  /api/races, /api/races/<id>, /api/weeks, /api/weeks/<clé>, /api/moments   les réponses publiées par le PC
    POST /api/moments/favorite   une étoile, reprise par le PC à son prochain envoi
    GET  /media/posters/…, /media/circuits/…   une image publiée ; tout le reste de /media/ est une vidéo, lue sur le PC (`pc`)
    /api/pc, /device/…           l'allumage du PC (`pc.route`)
    /sync/…                      ce que le PC envoie, avec son jeton
    GET  /…                      l'interface, publiée par le PC : elle ne contient rien de personnel

Tout le reste demande un appareil connecté. Bibliothèque standard seulement.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Protocol
from urllib.parse import unquote, urlsplit

from ..formats import dumps
from ..remote_pc import hub
from .access import BROWSER, SESSION_S, Access, Throttle
from .store import MAX_FILE, Store, StoreError

COOKIE = "iretro"
IMAGES = ("posters/", "circuits/")      # les images que le PC publie
MAX_BODY = 4096                 # une demande de la page
BODY_S = 10.0                   # et le temps qu'elle a pour arriver en entier
MAX_MANIFEST = 8 << 20
MAX_CONNECTIONS = 200           # au-delà, une connexion est fermée aussitôt : la mémoire du VPS tient
PROTECTION = {                  # sur toutes les réponses, vidéos comprises
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                               "font-src 'self' data:; media-src 'self'; object-src 'none'; base-uri 'none'; "
                               "form-action 'self'; frame-ancestors 'none'",
    "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex, nofollow",
}
HTTPS_ONLY = "max-age=31536000"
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


class _Body:
    """Le corps d'une demande, et rien d'autre : pas un octet de la demande suivante ne se lit par ici, et ce qui reste
    à lire se sait."""

    def __init__(self, stream, length: int):
        self._stream, self.left = stream, length

    def read(self, size: int) -> bytes:
        return self._took(self._stream.read(min(size, self.left)))

    def read1(self, size: int) -> bytes:
        """Ce qui est déjà arrivé, sans attendre le reste."""
        return self._took(self._stream.read1(min(size, self.left)))

    def _took(self, data: bytes) -> bytes:
        self.left -= len(data)
        return data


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
    def send_response(self, code: int, message: str | None = None) -> None:
        """Les protections partent avec toute réponse, celles de `pc` et du serveur de Python comprises."""
        super().send_response(code, message)
        for k, v in PROTECTION.items():
            self.send_header(k, v)
        if self.secure:
            self.send_header("Strict-Transport-Security", HTTPS_ONLY)

    def _send(self, status: int, content_type: str, body: bytes, extra: dict | None = None) -> None:
        self._answered = True
        self.send_response(status)
        for k, v in {"Content-Type": content_type, "Content-Length": str(len(body)), "Cache-Control": "no-store", **(extra or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, doc: object, status: int = 200, extra: dict | None = None) -> None:
        self._send(status, "application/json; charset=utf-8", dumps(doc, compact=True), extra)

    def _error(self, status: int, message: str) -> None:
        """Une demande refusée avant d'avoir été lue ferme la connexion : son corps y traînerait encore."""
        self.close_connection = self.close_connection or self.rfile.left > 0
        self._json({"error": message}, status, {"Connection": "close"} if self.close_connection else None)

    def _length(self) -> int | None:
        """La longueur du corps ; None si elle n'est pas dite, ou pas d'une seule façon : le proxy et ce serveur
        doivent voir la demande finir au même endroit."""
        said = self.headers.get_all("Content-Length") or ([] if self.command in ("POST", "PUT") else ["0"])
        if self.headers.get("Transfer-Encoding") is not None or len(said) != 1 or not re.fullmatch(r"[0-9]{1,12}", said[0].strip()):
            return None
        return int(said[0])

    def _body(self, limit: int, *, slow: bool = False) -> bytes | None:
        """Le corps de la demande ; None, et la réponse est faite, s'il est trop long. TimeoutError s'il n'est pas arrivé
        en entier en `BODY_S` secondes : envoyé au compte-gouttes, il garderait un fil occupé. `slow` : un envoi du PC,
        qui a tout son temps tant qu'il avance."""
        if self.rfile.left > limit:
            self._error(413, "demande trop longue")
            return None
        end, pieces = time.monotonic() + BODY_S, []
        try:
            while self.rfile.left:
                if not slow:
                    self.connection.settimeout(max(0.001, end - time.monotonic()))
                pieces.append(self.rfile.read1(self.rfile.left))
                if not pieces[-1]:
                    raise ConnectionError("demande coupée")
        finally:
            self.connection.settimeout(self.timeout)
        return b"".join(pieces)

    def _json_body(self, limit: int = MAX_BODY, *, slow: bool = False) -> dict | None:
        body = self._body(limit, slow=slow)
        if body is None:
            return None
        try:
            doc = json.loads(body or b"{}")
        except (ValueError, RecursionError):
            doc = None
        if not isinstance(doc, dict):
            self._error(400, "demande illisible")
            return None
        return doc

    # ---------------------------------------------------------------- qui demande
    def _address(self) -> str:
        """L'adresse du visiteur, donnée par le proxy (le dernier ajout : le reste, le visiteur l'écrit lui-même)."""
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[-1].strip()

    @property
    def _cookie_name(self) -> str:
        """« __Host- » : le navigateur n'accepte ce cookie que de cette adresse, en HTTPS. Une page voisine (toutes les
        adresses en sslip.io se partagent le même site) ne peut ni le remplacer ni le masquer."""
        return f"__Host-{COOKIE}" if self.secure else COOKIE

    def _cookie(self) -> str | None:
        """Lu à la main : un cookie mal écrit, posé par une page voisine, n'empêche pas de trouver le nôtre."""
        pairs = (part.strip().partition("=") for part in "; ".join(self.headers.get_all("Cookie") or []).split(";"))
        return next((value for name, _, value in pairs if name == self._cookie_name), None)

    def _bearer(self) -> str | None:
        kind, _, token = (self.headers.get("Authorization") or "").partition(" ")
        return token.strip() if kind.lower() == "bearer" else None

    def _signed_in(self) -> bool:
        return self.access.device(self._cookie(), BROWSER) is not None

    def _from_elsewhere(self) -> bool:
        """Une autre page demande des données ou une vidéo d'ici : le navigateur le dit lui-même."""
        return self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site")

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
        """Répond, puis s'assure qu'il ne reste rien de cette demande dans la connexion, que le proxy garde ouverte et
        prête à d'autres visiteurs : le reste passerait pour le début de la demande suivante."""
        self._answered = False
        length, stream = self._length(), self.rfile
        self.rfile = _Body(stream, length or 0)
        try:
            if length is None or (length and self.command not in ("POST", "PUT")):
                self.close_connection = True
                return self._error(411 if length is None else 400, "longueur attendue" if length is None else "demande illisible")
            path = unquote(self.path.partition("?")[0])
            if path.startswith("/device/"):      # l'ESP32 et le PC : leur jeton est contrôlé par `pc`
                if not (self.pc and self.pc.route(self, self.command, path)):
                    self._error(404, "adresse inconnue")
                return None
            answer(path)
        except (ConnectionError, TimeoutError):
            self.close_connection = True         # le lecteur a sauté ailleurs dans la vidéo : normal
        except Exception:  # noqa: BLE001  (une demande qui échoue ne doit pas arrêter le service)
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {self.command}", file=sys.stderr)
            traceback.print_exc()
            self.close_connection = True
            if not self._answered:
                self._error(500, "La page a eu un problème.")
        finally:
            self.close_connection = self.close_connection or self.rfile.left > 0
            self.rfile = stream

    def _get(self, path: str) -> None:
        if path.startswith(("/api/", "/media/")) and self._from_elsewhere():
            return self._error(403, "demande refusée : elle ne vient pas de la page")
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
            # Corps lu, même s'il ne dit rien : la connexion peut resservir.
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
        return {"Set-Cookie": f"{self._cookie_name}={token}; Path=/; Max-Age={SESSION_S}; HttpOnly; SameSite=Strict" + ("; Secure" if self.secure else "")}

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
        # La photo d'un circuit peut être refaite, mais un virage en lit une dizaine de morceaux : gardés le temps de la regarder.
        kept = {"assets/": "public, max-age=31536000, immutable", "circuits/": "private, max-age=3600"}
        extra = next(({"Cache-Control": rule} for start, rule in kept.items() if path.startswith(start)), {})
        self._send(200, entry["type"], data, {**extra, **({"Content-Encoding": "gzip"} if gzipped else {}), "Vary": "Accept-Encoding"})

    def _interface(self, path: str) -> None:
        if path.startswith(("api/", *IMAGES)):
            return self._error(404, "adresse inconnue")
        if self.store.read(path) is None:
            if re.search(r"\.\w+$", path):
                return self._error(404, "fichier inconnu")
            path = "index.html"
        if self.store.read(path) is None:
            return self._send(503, "text/plain; charset=utf-8", "Le PC n’a encore rien envoyé.".encode())
        return self._published(path, missing="fichier inconnu")

    def _media(self, path: str) -> None:
        if path.startswith(IMAGES):
            return self._published(path, missing="image introuvable")
        if self.pc is None:
            return self._error(503, "Le PC ne répond pas.")
        return self.pc.media(self, path)

    # ---------------------------------------------------------------- ce que le PC envoie
    def _sync_post(self, path: str) -> None:
        if self.access.device(self._bearer(), "pc") is None:
            return self._error(401, "jeton refusé")
        body = self._json_body(MAX_MANIFEST, slow=True)
        if body is None:
            return None
        try:
            if path == "/sync/plan":
                return self._json(self.store.plan(body.get("publication")))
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
        body = self._body(MAX_FILE, slow=True)
        if body is None:
            return None
        try:
            self.store.put_file(path.removeprefix("/sync/files/"), body)
        except StoreError as e:
            return self._error(422, str(e))
        return self._json({})


class RemoteServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128     # une page demande tout d'un coup ; 5, la valeur de Python, la ferait attendre

    def __init__(self, *args, **kwargs):
        self._free = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address) -> None:
        if not self._free.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:    # pas de fil de plus : la place est rendue
            self._free.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._free.release()

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class _Pc:
    """Le hub de l'allumage du PC, sous la forme attendue ici."""

    def __init__(self, access: Access):
        self._hub = hub.WakeHub(lambda role, token: access.device(token, role) is not None)
        self.media = self._hub.media

    def route(self, request: BaseHTTPRequestHandler, method: str, path: str) -> bool:
        return hub.route(self._hub, request, method, path)


def make_server(folder: Path, port: int, *, pc: PcLink | None = None, secure: bool = True) -> RemoteServer:
    """Serveur prêt à tourner (port 0 : un port libre)."""
    folder = Path(folder)
    access = Access(folder)
    handler = type("BoundHandler", (Handler,), {"store": Store(folder), "access": access,
                                                "throttle": Throttle(), "pc": pc or _Pc(access), "secure": secure})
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
