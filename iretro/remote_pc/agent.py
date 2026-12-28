"""Côté PC : il appelle le VPS, lui envoie les vidéos demandées, et s'éteint quand plus personne ne regarde.

    python -m iretro.remote_pc.agent

Lancé au démarrage de Windows, sans session ouverte (`iretro.remote_pc.boot`). Sans adresse ni jeton dans
`[reveil]` de config.toml, il s'arrête aussitôt : rien ne tourne et rien ne sort du PC. Changés pendant qu'il tourne,
ils comptent tout de suite : un PC délié ne répond plus à l'ancienne page.

Il n'écoute sur aucun port. Le VPS ne peut lui demander qu'une chose : un morceau d'une vidéo de iRacingRetro/
(`iretro.media`). Aucune action, aucun autre fichier. Protocole : docs/allumage-a-distance.md.
"""
from __future__ import annotations

import http.client
import json
import random
import ssl
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from ..awake import keep_awake as keep_pc_awake
from ..config import ErreurConfig, Reveil, config
from ..media import media_file
from . import power
from .hub import CHUNK, POLL_S

WORKERS = 4               # demandes en même temps : deux lecteurs, un morceau d'avance chacun
TIMEOUT_S = POLL_S + 20
RETRY_MAX_S = 30.0
REFUSED_RETRY_S = 300.0   # jeton refusé : insister ne sert à rien
TICK_S = 5.0
SHUTDOWN_RETRY_S = 600.0
JOURNAL_MAX = 1 << 20


class LinkError(Exception):
    """Le VPS a répondu autre chose que prévu."""


class Refused(LinkError):
    """Jeton refusé."""


def link_address(address: str) -> tuple[bool, str, int, str]:
    """(https ?, machine, port, début du chemin). Le jeton ne voyage jamais en clair : http n'est permis que
    vers la machine elle-même, pour les essais."""
    url = urlsplit(address)
    local = url.hostname in ("127.0.0.1", "localhost")
    if url.scheme not in ("https", "http") or not url.hostname or (url.scheme == "http" and not local):
        raise ErreurConfig("[reveil] adresse : une adresse https:// est attendue")
    secure = url.scheme == "https"
    return secure, url.hostname, url.port or (443 if secure else 80), url.path.rstrip("/")


class Link:
    """Une connexion au VPS, gardée ouverte et refaite après une panne. Une par fil."""

    def __init__(self, address: str, token: str):
        self._secure, self._host, self._port, self._prefix = link_address(address)
        self._auth = {"Authorization": f"Bearer {token}"}
        self._conn: http.client.HTTPConnection | None = None

    def call(self, method: str, path: str, body: bytes = b"", headers: dict | None = None) -> tuple[int, dict]:
        if self._conn is None:
            self._conn = (http.client.HTTPSConnection(self._host, self._port, timeout=TIMEOUT_S,
                                                      context=ssl.create_default_context()) if self._secure
                          else http.client.HTTPConnection(self._host, self._port, timeout=TIMEOUT_S))
        try:
            self._conn.request(method, self._prefix + path, body=body if method == "POST" else None,
                               headers={**self._auth, **(headers or {})})
            answer = self._conn.getresponse()
            data = answer.read()
        except (OSError, http.client.HTTPException):
            self.close()
            raise
        if answer.status in (401, 403):
            raise Refused(f"jeton refusé ({answer.status})")
        try:
            doc = json.loads(data)
        except ValueError:
            doc = None
        return answer.status, doc if isinstance(doc, dict) else {}

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None


def read_piece(root: Path, path: str, start: int, length: int) -> tuple[int, int, str, bytes]:
    """(statut, taille de la vidéo, type, octets). Toute demande hors des vidéos ou du fichier vaut 404."""
    found = media_file(root, path)
    if found is None or start < 0 or not 0 <= length <= CHUNK:
        return 404, 0, "", b""
    target, kind = found
    with target.open("rb") as f:
        size = f.seek(0, 2)
        f.seek(start)
        data = f.read(length)
    return (200, size, kind, data) if len(data) == length else (404, 0, "", b"")


class Agent:
    """`root` rend le dossier des données à chaque demande : il peut être déplacé pendant que l'agent tourne."""

    def __init__(self, address: str, token: str, root: Callable[[], Path], *, extinction: bool = False,
                 delay_s: float = 900.0, in_use=power.in_use, analysing=power.analysing, uptime_s=power.uptime_s,
                 keep_awake=keep_pc_awake, shut_down=power.shut_down, say=print, clock=time.monotonic,
                 settled: Callable[[], bool] = lambda: True, woken: bool = False):
        self._link = lambda: Link(address, token)
        self._link()                    # adresse invalide : dit tout de suite
        self._root, self._extinction, self._delay_s = root, extinction, delay_s
        self._in_use, self._analysing, self._uptime_s = in_use, analysing, uptime_s
        self._keep_awake, self._shut_down, self._say, self._clock = keep_awake, shut_down, say, clock
        self._settled = settled         # faux quand les réglages ne sont plus ceux d'ici
        self._lock = threading.Lock()
        self._stop, self._leaving = threading.Event(), threading.Event()
        self._started = clock()
        self._watched: float | None = None
        self.woken = woken              # allumé à distance : le reste après un changement de réglages
        self._met = False               # le VPS a déjà répondu
        self._not_before = 0.0
        self._last_error = ""

    # ---------------------------------------------------------------- liaison
    def _learn(self, doc: dict) -> None:
        idle = doc.get("idle_s")
        with self._lock:
            if isinstance(idle, (int, float)):
                self._watched = max(self._watched or 0.0, self._clock() - idle)
            # Retenu une fois pour toutes : le VPS l'oublie s'il redémarre ou si la liaison se coupe.
            if doc.get("woken") is True and self._uptime_s() < power.FRESH_BOOT_S:
                self.woken = True
            first, self._met = not self._met, True
            recovered, self._last_error = self._last_error, ""
        if first or recovered:
            self._say("Relié au VPS.")

    def _serve(self, link: Link, job: dict) -> None:
        try:
            status, size, kind, data = read_piece(self._root(), str(job["path"]), int(job["start"]), int(job["length"]))
        except OSError as e:
            self._say(f"Vidéo illisible : {e}")
            status, size, kind, data = 404, 0, "", b""
        try:
            link.call("POST", "/device/pc/answer", data, {"X-Job": str(int(job["id"])), "X-Status": str(status),
                                                          "X-Size": str(size), "X-Type": kind})
        except (ConnectionError, http.client.HTTPException):
            pass        # le lecteur a sauté ailleurs : le VPS coupe au lieu de recevoir pour rien

    def _work(self) -> None:
        link, pause = self._link(), 1.0
        while not self._stop.is_set():
            if self._leaving.is_set():
                self._stop.wait(1.0)
                continue
            try:
                status, doc = link.call("GET", f"/device/pc/next?wait={POLL_S:.0f}")
                if status != 200 or "woken" not in doc:
                    raise LinkError(f"réponse {status} inattendue du VPS")
                self._learn(doc)
                pause = 1.0
                if doc.get("job") and not self._stop.is_set():
                    self._serve(link, doc["job"])
            except Exception as e:  # noqa: BLE001  (réseau pas encore là, VPS en panne : réessayer, toujours)
                link.close()
                with self._lock:
                    new, self._last_error = str(e) != self._last_error, str(e)
                if new:
                    self._say(f"VPS injoignable : {e}")
                self._stop.wait(REFUSED_RETRY_S if isinstance(e, Refused) else pause * random.uniform(0.5, 1.0))
                pause = min(pause * 2, RETRY_MAX_S)
        link.close()

    # ---------------------------------------------------------------- extinction
    def tick(self) -> bool:
        """Tient le PC éveillé si quelqu'un regarde, l'éteint sinon. Vrai quand l'arrêt est lancé."""
        now = self._clock()
        with self._lock:
            watched, woken = self._watched, self.woken
        idle = now - max(self._started, watched or 0.0)
        self._keep_awake(watched is not None and now - watched < self._delay_s)
        if now < self._not_before or not self._extinction or not woken or idle < self._delay_s:
            return False        # sans interroger Windows toutes les 5 s pour rien
        if not power.may_shut_down(enabled=self._extinction, woken=woken, idle_s=idle, delay_s=self._delay_s,
                                   in_use=self._in_use(), analysing=self._analysing(self._root())):
            return False
        self._leaving.set()
        link = self._link()
        try:
            status, _ = link.call("POST", f"/device/pc/bye?idle={self._delay_s:.0f}")
        except (OSError, http.client.HTTPException, LinkError):
            status = 0          # VPS injoignable : personne ne peut regarder
        finally:
            link.close()
        if status == 409:       # quelqu'un vient de revenir ; la prochaine attente longue dira depuis quand
            self._leaving.clear()
            return False
        self._say(f"Plus personne ne regarde depuis {idle / 60:.0f} min : le PC s'éteint.")
        if self._shut_down():
            return True
        self._say("Windows a refusé l'arrêt.")
        self._not_before = now + SHUTDOWN_RETRY_S
        self._leaving.clear()
        return False

    def run(self) -> bool:
        """Tourne jusqu'à l'extinction du PC (vrai), ou jusqu'à `stop` ou un changement de réglages (faux)."""
        workers = [threading.Thread(target=self._work, name=f"liaison-{i}", daemon=True) for i in range(WORKERS)]
        for t in workers:
            t.start()
        while not self._stop.is_set():
            if not self._settled():
                self.stop()
                break
            try:
                if self.tick():
                    return True
            except Exception as e:  # noqa: BLE001  (réglages illisibles un instant : le PC reste allumé, la vidéo passe)
                self._say(f"Extinction pas vérifiée : {e}")
            self._stop.wait(TICK_S)
        return False

    def stop(self) -> None:
        self._stop.set()


def journal(message: str) -> None:
    """iRacingRetro/logs/reveil.log, ouvert le temps d'écrire : un fichier gardé ouvert empêcherait de
    déplacer le dossier des données."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n"
    try:
        f = config().sorties / "logs" / "reveil.log"
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > JOURNAL_MAX:
            f.replace(f.with_name("reveil.1.log"))
        with f.open("a", encoding="utf-8") as out:
            out.write(line)
    except (OSError, ErreurConfig):
        if sys.stderr is not None:
            sys.stderr.write(line)


def configured(settings: Reveil) -> bool:
    return bool(settings.adresse and settings.jeton)


def _unchanged(settings: Reveil) -> bool:
    try:
        return config().reveil == settings
    except ErreurConfig:
        return True             # fichier illisible un instant : on garde ce qu'on sait


def main() -> int:
    woken = False
    while configured(settings := config().reveil):
        agent = Agent(settings.adresse, settings.jeton, lambda: config().sorties, extinction=settings.extinction,
                      delay_s=settings.delai_extinction_min * 60, say=journal, woken=woken, settled=lambda s=settings: _unchanged(s))
        journal("Agent démarré" + (", extinction seule activée." if settings.extinction else "."))
        try:
            if agent.run():
                return 0
        except KeyboardInterrupt:
            agent.stop()
            return 0
        woken = agent.woken
        journal("Réglages changés.")
    print("Accès à distance non réglé ([reveil] adresse et jeton de config.toml) : rien à faire.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
