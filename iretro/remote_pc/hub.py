"""Côté VPS : allumer le PC fixe à la demande et lire ses vidéos, sans aucun port ouvert chez soi.

La box 5G ne laisse entrer aucune connexion : l'ESP32 (« relay ») et le PC (« pc ») appellent donc
eux-mêmes le VPS, par des attentes longues, et le hub leur répond quand il a quelque chose pour eux.

    page web ── /api/pc/* ──> hub <── GET /device/wake ────── ESP32 ── Wake on LAN ──> PC
             ── /media/… ──>      <── GET /device/pc/next ─── PC (iretro.remote_pc.agent)
                                  <── POST /device/pc/answer  (les octets de la vidéo)

Le serveur web du VPS garde pour lui TLS, la connexion des appareils et les jetons. Il crée un
`WakeHub(authorized)` et lui passe les demandes par `route` et `WakeHub.media`. Rien n'est écrit sur le
disque : après un redémarrage du VPS, l'ESP32 et le PC se représentent d'eux-mêmes.
Protocole : docs/allumage-a-distance.md. Bibliothèque standard seulement.
"""
from __future__ import annotations

import json
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

POLL_S = 25.0             # attente longue du PC ; renouvelée aussitôt
RELAY_POLL_S = 50.0       # celle de l'ESP32, au plus
PC_SILENT_S = 40.0        # PC considéré éteint sans demande depuis ce temps (attente longue + marge)
RELAY_SILENT_S = 75.0
START_MAX_S = 300.0       # réveil demandé, PC toujours muet : « failed »
STOPPING_S = 30.0         # après l'au revoir du PC, le temps qu'il s'éteigne vraiment
RESEND_S = 15.0           # le paquet est renvoyé tant que le PC ne répond pas (perdu, ou PC pas encore éteint)
CHUNK = 4 << 20           # morceau de vidéo demandé au PC : borne la mémoire du VPS (2 par lecteur)
PIECE = 64 << 10
REOFFER_S = 5.0           # morceau remis à un fil dont la connexion est morte sans le dire : proposé à un autre
ANSWER_S = 20.0           # le PC doit commencer à répondre, puis avancer, dans ce délai

Authorized = Callable[[str, str], bool]


class PcUnreachable(Exception):
    """Le PC est éteint, ou s'est tu en route."""


class Job:
    """Un morceau de vidéo demandé au PC. `pieces` reçoit les octets, puis None, ou une exception."""

    def __init__(self, number: int, path: str, start: int, length: int):
        self.id, self.path, self.start, self.length = number, path, start, length
        self.pieces: queue.Queue = queue.Queue()
        self.ready = threading.Event()     # le PC a répondu : status, size et kind sont connus
        self.status, self.size, self.kind = 0, 0, ""
        self.cancelled = False

    def fail(self) -> None:
        self.pieces.put(PcUnreachable())
        self.ready.set()


class WakeHub:
    """`authorized(role, token)` dit si ce jeton est celui d'un appareil de ce rôle (« pc » ou « relay »)."""

    def __init__(self, authorized: Authorized, clock=time.monotonic, now=lambda: datetime.now(UTC)):
        self.authorized, self._clock, self._now = authorized, clock, now
        self._cond = threading.Condition()
        self._jobs: deque[Job] = deque()
        self._running: dict[int, Job] = {}
        self._number = 0
        self._pc_seen: float | None = None        # dernière demande du PC
        self._relay_seen: float | None = None
        self._watched: float | None = None        # quelqu'un regarde
        self._asked: float | None = None          # réveil demandé, PC pas encore là
        self._sent: float | None = None           # dernier ordre donné à l'ESP32
        self._bye: float | None = None
        self._woken = False                       # le PC s'est allumé à notre demande
        self._boot_s: float | None = None         # durée du dernier démarrage
        self._on_since: float | None = None
        self._polls: list[object] = []            # attentes du PC, la plus récente en dernier

    # ---------------------------------------------------------------- état
    def _ago(self, t: float | None) -> float:
        return float("inf") if t is None else self._clock() - t

    def _current(self) -> str:
        if self._ago(self._pc_seen) < PC_SILENT_S:
            return "on"
        if self._asked is not None:
            return "waking" if self._ago(self._asked) < START_MAX_S else "failed"
        return "stopping" if self._ago(self._bye) < STOPPING_S else "off"

    def _since(self, name: str) -> str | None:
        """L'heure où cet état a vraiment commencé, pas celle où une page l'a demandé."""
        if name == "off":
            started = (self._bye, STOPPING_S) if self._bye is not None else (self._pc_seen, PC_SILENT_S)
        else:
            started = {"on": (self._on_since, 0.0), "waking": (self._asked, 0.0), "failed": (self._asked, START_MAX_S),
                       "stopping": (self._bye, 0.0)}[name]
        if started[0] is None:
            return None
        return (self._now() - timedelta(seconds=self._ago(started[0]) - started[1])).isoformat(timespec="seconds")

    def state(self) -> dict:
        """La réponse de GET /api/pc."""
        with self._cond:
            name = self._current()
            eta = self._boot_s
            if eta is not None and name == "waking":
                eta = max(0.0, eta - self._ago(self._asked))
            return {"state": name, "since": self._since(name), "relay_online": self._ago(self._relay_seen) < RELAY_SILENT_S,
                    "eta_s": None if eta is None or name == "on" else round(eta)}

    def wake(self) -> dict:
        """Demande le réveil ; sans effet si le PC est là ou déjà en route."""
        with self._cond:
            if self._current() not in ("on", "waking"):
                self._asked, self._sent = self._clock(), None
                self._cond.notify_all()
        self.watching()     # celui qui réveille le PC l'attend : l'extinction se compte à partir d'ici
        return self.state()

    def watching(self) -> None:
        with self._cond:
            self._watched = self._clock()

    # ---------------------------------------------------------------- ESP32
    def relay_wait(self, wait_s: float) -> bool:
        """Attend un ordre de réveil au plus `wait_s` ; vrai s'il faut envoyer le paquet maintenant."""
        end = self._clock() + min(max(wait_s, 0.0), RELAY_POLL_S)
        with self._cond:
            while True:
                self._relay_seen = self._clock()
                if self._current() == "waking" and self._ago(self._sent) >= RESEND_S:
                    self._sent = self._clock()
                    return True
                left = end - self._clock()
                if left <= 0:
                    return False
                due = RESEND_S - self._ago(self._sent) if self._current() == "waking" else left
                self._cond.wait(max(0.01, min(left, due)))

    # ---------------------------------------------------------------- PC
    def _pc_here(self) -> None:
        if self._current() != "on":
            self._woken = self._asked is not None and self._ago(self._asked) < 2 * START_MAX_S
            if self._woken:
                self._boot_s = self._ago(self._asked)
            self._asked = self._bye = None
            self._on_since = self._clock()
        self._pc_seen = self._clock()

    def pc_wait(self, wait_s: float) -> tuple[dict, Job | None]:
        """Ce que le PC doit savoir (réveillé par nous ? regardé depuis quand ?) et le morceau à lire, s'il y en a un."""
        end = self._clock() + min(max(wait_s, 0.0), POLL_S)
        with self._cond:
            self._pc_here()
            job, me = None, object()
            self._polls.append(me)
            try:
                while job is None:
                    # La plus récente d'abord : après une coupure, les plus vieilles attentes n'ont plus personne au bout.
                    while self._jobs and job is None and self._polls[-1] is me:
                        job = self._jobs.popleft()
                        if job.cancelled:
                            job = None
                    left = end - self._clock()
                    if job is not None or left <= 0:
                        break
                    self._cond.wait(left)
            finally:
                self._polls.remove(me)
                self._cond.notify_all()         # à la suivante, s'il reste des morceaux
            if job is not None:
                self._running[job.id] = job
            idle = self._ago(self._watched)
            return {"woken": self._woken, "idle_s": None if idle == float("inf") else round(idle, 1),
                    "job": job and {"id": job.id, "path": job.path, "start": job.start, "length": job.length}}, job

    def pc_bye(self, idle_s: float) -> bool:
        """Le PC veut s'éteindre, faute de spectateur depuis `idle_s`. Faux si quelqu'un est revenu entre-temps :
        ce que le PC sait date de sa dernière attente longue."""
        with self._cond:
            if self._ago(self._watched) < idle_s:
                return False
            self._pc_seen, self._woken, self._bye = None, False, self._clock()
            for job in [*self._jobs, *self._running.values()]:
                job.fail()
            self._jobs.clear()
            self._running.clear()
            return True

    def _take(self, number: int) -> Job | None:
        with self._cond:
            self._pc_here()
            job = self._running.pop(number, None) or next((j for j in self._jobs if j.id == number), None)
            if job in self._jobs:         # déjà proposé à un autre, mais le premier répond enfin
                self._jobs.remove(job)
            return job

    def _give_back(self, job: Job) -> None:
        with self._cond:
            if self._running.pop(job.id, None) is not None:
                self._jobs.appendleft(job)
                self._cond.notify_all()

    # ---------------------------------------------------------------- vidéos
    def _ask(self, path: str, start: int, length: int) -> Job:
        with self._cond:
            if self._current() != "on":
                raise PcUnreachable()
            self._number += 1
            job = Job(self._number, path, start, length)
            self._jobs.append(job)
            self._cond.notify_all()      # l'ESP32 attend sur la même condition : notify() pourrait ne réveiller que lui
            return job

    def _cancel(self, job: Job) -> None:
        job.cancelled = True
        with self._cond:
            self._running.pop(job.id, None)

    def _header(self, job: Job) -> Job:
        end = time.monotonic() + ANSWER_S
        while not job.ready.wait(max(0.0, min(REOFFER_S, end - time.monotonic()))):
            if time.monotonic() >= end:
                raise PcUnreachable()
            self._give_back(job)
        if not job.status:
            raise PcUnreachable()
        return job

    def media(self, request: BaseHTTPRequestHandler, path: str) -> None:
        """Répond à GET ou HEAD par la vidéo `path` (relatif à iRacingRetro/) lue sur le PC, Range compris."""
        self.watching()
        jobs: list[Job] = []

        def ask(start: int, length: int) -> Job:
            jobs.append(self._ask(path, start, length))
            return jobs[-1]

        started = False
        try:
            first = self._header(ask(0, 0))
            if first.status != 200:
                return _json(request, 404, {"error": "vidéo introuvable"})
            size = first.size
            span = _span(request.headers.get("Range"), size)
            if span is None:
                return _head(request, 416, first.kind, 0, {"Content-Range": f"bytes */{size}"})
            start, end, partial = span
            extra = {"Accept-Ranges": "bytes", "Cache-Control": "private, no-store"}
            if partial:
                extra["Content-Range"] = f"bytes {start}-{end - 1}/{size}"
            current = ask(start, min(CHUNK, end - start)) if request.command != "HEAD" and end > start else None
            if current:      # avant l'en-tête : une panne se dit encore par un 503
                self._header(current)
            started = True
            _head(request, 206 if partial else 200, first.kind, end - start, extra)
            at = start
            while current is not None:
                after = at + current.length
                ahead = ask(after, min(CHUNK, end - after)) if after < end else None   # un d'avance : pas de trou entre deux
                if self._header(current).status != 200 or current.size != size:
                    raise PcUnreachable()         # effacée ou remplacée entre deux morceaux
                self._copy(current, request)
                self.watching()
                at, current = after, ahead
        except PcUnreachable:
            if started:
                request.close_connection = True   # réponse coupée : le lecteur redemandera la suite
            else:
                _json(request, 503, {"error": "Le PC ne répond pas."})
        except OSError:
            request.close_connection = True       # le lecteur est parti (saut dans la vidéo) : normal
        finally:
            for job in jobs:
                self._cancel(job)

    @staticmethod
    def _copy(job: Job, request: BaseHTTPRequestHandler) -> None:
        left = job.length
        while True:
            try:
                piece = job.pieces.get(timeout=ANSWER_S)
            except queue.Empty:
                raise PcUnreachable() from None
            if isinstance(piece, Exception):
                raise piece
            if piece is None:
                if left:
                    raise PcUnreachable()
                return
            left -= len(piece)
            request.wfile.write(piece)

    # ---------------------------------------------------------------- demandes des appareils
    def _next(self, request: BaseHTTPRequestHandler, wait_s: float) -> None:
        doc, job = self.pc_wait(wait_s)
        try:
            _json(request, 200, doc)
        except OSError:
            if job is not None:
                self._give_back(job)       # le PC a coupé pendant l'attente : un autre de ses fils la prendra
            raise

    def _answer(self, request: BaseHTTPRequestHandler) -> None:
        def number(name: str) -> int:
            text = request.headers.get(name) or ""
            return int(text) if re.fullmatch(r"[0-9]{1,18}", text) else -1

        job, length = self._take(number("X-Job")), number("Content-Length")
        if job is None or job.cancelled or length != (job.length if number("X-Status") == 200 else 0):
            if job is not None:
                job.fail()
            request.close_connection = True      # corps non lu
            return _json(request, 410, {"error": "morceau plus attendu"})
        kind = request.headers.get("X-Type") or ""
        job.size, job.kind = number("X-Size"), kind if re.fullmatch(r"video/[a-z0-9.+-]+", kind) else "application/octet-stream"
        job.status = number("X-Status")
        job.ready.set()
        previous = request.connection.gettimeout()
        request.connection.settimeout(ANSWER_S)
        try:
            while length > 0:
                piece = request.rfile.read(min(PIECE, length))
                if not piece or job.cancelled:
                    raise ConnectionError("réponse du PC interrompue")
                job.pieces.put(piece)
                length -= len(piece)
        except OSError:
            job.fail()
            request.close_connection = True
            return
        finally:
            request.connection.settimeout(previous)
        job.pieces.put(None)
        _json(request, 200, {})

    def device(self, request: BaseHTTPRequestHandler, method: str, path: str) -> None:
        """Les demandes /device/… : le jeton d'abord, puis l'action."""
        role = "relay" if path == "/device/wake" else "pc"
        scheme, _, token = (request.headers.get("Authorization") or "").partition(" ")
        if scheme != "Bearer" or not token or not self.authorized(role, token):
            request.close_connection = True      # un corps éventuel n'est pas lu
            return _json(request, 401, {"error": "jeton refusé"})
        query = parse_qs(urlsplit(request.path).query)

        def seconds(name: str) -> float:
            text = query.get(name, ["0"])[0]
            return float(text) if re.fullmatch(r"\d{1,6}", text, re.ASCII) else 0.0

        wait_s = seconds("wait")
        action = (method, path)
        if action == ("GET", "/device/wake"):
            return _text(request, "wake\n" if self.relay_wait(wait_s) else "wait\n")
        if action == ("GET", "/device/pc/next"):
            return self._next(request, wait_s)
        if action == ("POST", "/device/pc/answer"):
            return self._answer(request)
        if action == ("POST", "/device/pc/bye"):
            return _json(request, 200 if self.pc_bye(seconds("idle")) else 409, {})
        request.close_connection = True
        return _json(request, 404, {"error": "adresse inconnue"})


def route(hub: WakeHub, request: BaseHTTPRequestHandler, method: str, path: str) -> bool:
    """Répond si l'adresse est au hub. /api/pc… : le serveur a déjà vérifié la connexion de l'appareil et
    l'origine. /device/… : sans connexion, le jeton est vérifié ici."""
    if path.startswith("/device/"):
        try:
            hub.device(request, method, path)
        except OSError:
            request.close_connection = True
        return True
    if (method, path) == ("GET", "/api/pc"):
        _json(request, 200, hub.state())
    elif (method, path) == ("POST", "/api/pc/wake"):
        _json(request, 200, hub.wake())
    elif (method, path) == ("POST", "/api/pc/watching"):
        hub.watching()
        _json(request, 200, hub.state())
    else:
        return False
    return True


# ---------------------------------------------------------------- HTTP
def _span(header: str | None, size: int) -> tuple[int, int, bool] | None:
    """(début, fin exclue, partiel) d'un en-tête Range ; None : hors du fichier. Une forme inconnue
    (plusieurs plages) vaut le fichier entier, comme le permet HTTP."""
    m = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", header or "")
    if not m or not (m[1] or m[2]):
        return 0, size, False
    if not m[1]:
        start, end = max(0, size - int(m[2])), size
    else:
        start, end = int(m[1]), min(int(m[2]) + 1, size) if m[2] else size
    return (start, end, True) if start < end else None


def _head(request: BaseHTTPRequestHandler, status: int, kind: str, length: int, extra: dict | None = None) -> None:
    request.send_response(status)
    request.send_header("Content-Type", kind)
    request.send_header("Content-Length", str(length))
    for name, value in (extra or {}).items():
        request.send_header(name, value)
    if request.close_connection:
        request.send_header("Connection", "close")
    request.end_headers()


def _body(request: BaseHTTPRequestHandler, status: int, kind: str, body: bytes) -> None:
    _head(request, status, kind, len(body), {"Cache-Control": "no-store"})
    if request.command != "HEAD":
        request.wfile.write(body)


def _json(request: BaseHTTPRequestHandler, status: int, doc: dict) -> None:
    _body(request, status, "application/json; charset=utf-8", json.dumps(doc, ensure_ascii=False).encode())


def _text(request: BaseHTTPRequestHandler, text: str) -> None:
    _body(request, 200, "text/plain; charset=utf-8", text.encode())
