"""Mes caméras de mesure, dans un jeu de caméras d'iRacing (.cam), le même pour tous les circuits.

iRacing laisse poser ses propres caméras et garde chaque jeu dans Documents/iRacing/cameras ; camera.ini dit lequel ouvrir pour un
circuit. Le format a été relevé sur des jeux enregistrés par le simulateur : une liste de caméras, puis des groupes qui les nomment.
Le SDK ne sait choisir qu'un groupe, jamais une caméra dans un groupe : ici, chaque caméra a le sien.
"""
from __future__ import annotations

import math
import re
import struct

FILE, SETTINGS = "iretro-mesure.cam", "camera.ini"
VERSION, RECORD, GROUP = 18, 184, 16424
ON_CAR = 3                      # accrochée à la voiture
# Une caméra : son nom, puis des nombres à ces places. Celles dont le rôle n'est pas connu gardent ce que le simulateur y met.
USUAL = {88: 0.2, 92: 1.0, 96: 1.0, 144: 100.0, 148: 10.0, 152: 8.0, 164: 0.5, 172: 70.0, 176: 150.0, 180: 1.0}

CHASE = "Chase"                 # celle d'iRacing, aux mêmes nombres : la vue de la course entière, et celle où une mesure commence et finit
ABOVE, BEHIND = "H60", "E01"    # celles qui mesurent : à la verticale de la voiture, et derrière elle pour ses feux
ABOVE_M, ABOVE_PX_PER_M = 60.0, 150.0       # sa hauteur ; ses pixels par mètre à la hauteur du point où elle est accrochée
LENS = 907.2                    # pixels : distance focale d'une caméra x tangente de son demi-champ ; mesuré sur deux circuits


def _camera(name: str, ahead: float, up: float, pitch: float, fov: float, lag: float) -> bytes:
    """Une caméra accrochée à `ahead` mètres devant et `up` au-dessus du point de référence de la voiture ; angles en radians."""
    out = bytearray(RECORD)
    out[:32] = name.encode("ascii").ljust(32, b"\0")
    struct.pack_into("<i", out, 32, ON_CAR)
    struct.pack_into("<i", out, 40, 1)
    for at, value in (USUAL | {52: ahead, 60: up, 68: pitch, 76: fov, 84: lag}).items():
        struct.pack_into("<f", out, at, value)
    return bytes(out)


def _group(name: str) -> bytes:
    called = name.encode("ascii").ljust(32, b"\0")
    return (struct.pack("<I", 0) + called + struct.pack("<I", 1) + called).ljust(GROUP, b"\0")


def encoded() -> bytes:
    """Le contenu du fichier .cam."""
    cameras = [_camera(CHASE, -6.0, 2.0, 0.25, 1.36136, 0.125),
               _camera(ABOVE, 0.0, ABOVE_M, math.pi / 2, 2 * math.atan(LENS / (ABOVE_M * ABOVE_PX_PER_M)), 0.0),
               _camera(BEHIND, -5.0, 0.9, 0.03, 0.5, 0.0)]
    count = struct.pack("<I", len(cameras))
    body = count + b"".join(cameras) + count + _group(CHASE) + _group(ABOVE) + _group(BEHIND)
    return struct.pack("<4sII", b"MACT", VERSION, len(body)) + body


def with_chosen(settings: bytes, track_path: str, camera_set: str) -> bytes:
    """camera.ini où ce circuit s'ouvre avec ce jeu de caméras. Rien d'autre n'y change."""
    title, line = f"[{track_path}]".encode(), f"LastTrackSet={camera_set}".encode()
    at = settings.lower().find(title.lower())
    if at < 0:
        gap = b"" if not settings or settings.endswith(b"\r\n\r\n") else b"\r\n"
        return settings + gap + title + b"\r\n" + line + b"\r\n"
    following = settings.find(b"\r\n[", at)
    end = len(settings) if following < 0 else following
    part, count = re.subn(rb"LastTrackSet=[^\r\n]*", lambda _: line, settings[at:end])
    return settings[:at] + (part if count else part.rstrip(b"\r\n") + b"\r\n" + line + b"\r\n") + settings[end:]
