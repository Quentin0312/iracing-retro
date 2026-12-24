"""Qui a le droit d'entrer : moi, par un mot de passe tapé une fois par appareil, et mes machines, par un jeton.

`access.json` (sur le VPS, lisible par le service seul) ne garde que des empreintes : le mot de passe par scrypt,
les jetons par SHA-256. Un jeton est tiré au hasard sur 256 bits ; celui d'un navigateur vit dans son cookie.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import deque
from pathlib import Path

from ..formats import write_bytes_atomic

FILENAME = "access.json"
BROWSER = "browser"                 # un appareil où j'ai tapé le mot de passe
MACHINES = ("pc", "relay")          # le PC fixe ; l'ESP32 qui l'allume
SESSION_S = 400 * 24 * 3600         # la plus longue vie qu'un navigateur accorde à un cookie
SEEN_EVERY_S = 6 * 3600             # la dernière visite n'est réécrite qu'à ce rythme
MIN_PASSWORD = 10
_HASHING = threading.BoundedSemaphore(2)     # une empreinte prend 32 Mo : cent demandes à la fois videraient la mémoire du VPS
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 << 20}


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password: str) -> dict:
    salt = os.urandom(16)
    key = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return {"salt": base64.b64encode(salt).decode(), "key": base64.b64encode(key).decode()}


class Access:
    """Le fichier des accès. Relu quand il change : `admin` le modifie pendant que le service tourne."""

    def __init__(self, folder: Path):
        self.path = Path(folder) / FILENAME
        self._lock = threading.RLock()
        self._read_at: int | None = None
        self._doc: dict = {}

    def _load(self) -> dict:
        try:
            written = self.path.stat().st_mtime_ns
            if written != self._read_at:
                self._doc = json.loads(self.path.read_text(encoding="utf-8"))
                self._read_at = written
        except FileNotFoundError:
            self._doc, self._read_at = {}, None
        self._doc.setdefault("password", None)
        self._doc.setdefault("devices", [])
        return self._doc

    def _save(self) -> None:
        write_bytes_atomic(self.path, json.dumps(self._doc, ensure_ascii=False, indent=1).encode())
        try:
            self.path.chmod(0o600)
        except OSError:
            pass
        self._read_at = self.path.stat().st_mtime_ns

    # ---------------------------------------------------------------- mot de passe
    def set_password(self, password: str) -> None:
        """Nouveau mot de passe : chaque navigateur devra le retaper. Les machines gardent leur jeton."""
        if len(password) < MIN_PASSWORD:
            raise ValueError(f"mot de passe trop court : {MIN_PASSWORD} caractères au moins")
        with self._lock:
            doc = self._load()
            doc["password"] = hash_password(password)
            doc["devices"] = [d for d in doc["devices"] if d["role"] != BROWSER]
            self._save()

    def check_password(self, password: str) -> bool:
        with self._lock:
            stored = self._load()["password"]
        # Sans mot de passe posé, même travail : la durée de la réponse ne dit rien.
        salt = base64.b64decode(stored["salt"]) if stored else b"\0" * 16
        with _HASHING:
            key = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
        return stored is not None and hmac.compare_digest(key, base64.b64decode(stored["key"]))

    # ---------------------------------------------------------------- appareils
    def add(self, role: str, name: str, now: float | None = None) -> str:
        """Un appareil de plus ; rend son jeton, qui n'est écrit nulle part. Une machine n'en a qu'un : le
        nouveau remplace l'ancien."""
        if role != BROWSER and role not in MACHINES:
            raise ValueError(f"rôle inconnu : {role}")
        token, now = secrets.token_urlsafe(32), time.time() if now is None else now
        with self._lock:
            doc = self._load()
            doc["devices"] = [d for d in doc["devices"] if (role == BROWSER or d["role"] != role) and not _expired(d, now)]
            doc["devices"].append({"id": secrets.token_hex(4), "role": role, "name": name[:80], "token": _digest(token),
                                   "created": int(now), "seen": int(now)})
            self._save()
        return token

    def device(self, token: str | None, role: str, now: float | None = None) -> dict | None:
        """L'appareil de ce rôle à qui est ce jeton, ou None."""
        if not token:
            return None
        digest, now = _digest(token), time.time() if now is None else now
        with self._lock:
            found = next((d for d in self._load()["devices"]
                          if d["role"] == role and hmac.compare_digest(d["token"], digest) and not _expired(d, now)), None)
            if found and now - found["seen"] > SEEN_EVERY_S:
                found["seen"] = int(now)
                self._save()
            return dict(found) if found else None

    def devices(self) -> list[dict]:
        with self._lock:
            return [{k: v for k, v in d.items() if k != "token"} for d in self._load()["devices"]]

    def revoke(self, device_id: str) -> bool:
        with self._lock:
            doc = self._load()
            kept = [d for d in doc["devices"] if d["id"] != device_id]
            if len(kept) == len(doc["devices"]):
                return False
            doc["devices"] = kept
            self._save()
            return True


def _expired(device: dict, now: float) -> bool:
    return device["role"] == BROWSER and now - device["seen"] > SESSION_S


class Throttle:
    """Freine qui essaie des mots de passe : 5 essais ratés par adresse en 15 minutes, 100 par heure en tout."""

    def __init__(self, per_address: int = 5, window_s: float = 900, total: int = 100, total_window_s: float = 3600):
        self.per_address, self.window_s, self.total, self.total_window_s = per_address, window_s, total, total_window_s
        self._failures: deque[tuple[float, str]] = deque()
        self._lock = threading.Lock()

    def attempt(self, address: str, now: float | None = None) -> bool:
        """Un essai de plus, compté raté d'avance : cent essais envoyés ensemble comptent pour cent. Faux : refusé."""
        now = time.monotonic() if now is None else now
        with self._lock:
            while self._failures and now - self._failures[0][0] > max(self.window_s, self.total_window_s):
                self._failures.popleft()
            recent = [t for t, a in self._failures if a == address and now - t <= self.window_s]
            overall = [t for t, _ in self._failures if now - t <= self.total_window_s]
            if len(recent) >= self.per_address or len(overall) >= self.total:
                return False
            self._failures.append((now, address))
            return True

    def succeeded(self, address: str) -> None:
        """C'était le bon mot de passe : cet essai ne compte plus."""
        with self._lock:
            last = next((f for f in reversed(self._failures) if f[1] == address), None)
            if last:
                self._failures.remove(last)
