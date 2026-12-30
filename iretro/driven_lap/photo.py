"""La photo d'un circuit vu d'au-dessus, préparée pour la carte : une image de tout le circuit, et des morceaux fins pour les
virages, que l'appli ne charge que là où on regarde.

La grande photo vient de la brique qui filme le replay d'en haut, circuit vide, le nord en haut. Noir pur : pas filmé. Ces
endroits deviennent transparents, d'un bord fondu.

  python -m iretro.driven_lap.photo photo.jpg photo.json iRacingRetro/courses/<course>

`photo.json` : `left_m`, `top_m` (place du coin en haut à gauche, en mètres vers l'est et le nord) et `m_per_px`. La course dit
de quel circuit il s'agit, et dans quel repère.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from ..ffmpeg import chemin_ffmpeg
from ..formats import DRIVEN_LAP, PHOTO_DIR, TRACK_PHOTO, circuit_folder
from ..version import code_version

WHOLE_M = 0.8                       # mètres par pixel : l'image de tout le circuit
CLOSE_M = (0.2, 0.1)                # les morceaux : un virage, puis de tout près
MASK_M = 0.4                        # où l'on cherche ce qui n'a pas été filmé
TILE_PX = 1024
BLACK = 12                          # sous ce niveau, un pixel est noir : la compression salit un peu le noir pur
HOLE_M, FADE_M = 2.4, 5.0           # un endroit pas filmé est noir sur au moins tant ; le bord s'efface sur tant
QUALITY = 80
ENCODERS = 4


def _bands(ffmpeg: str, source: Path, width: int, height: int, lines: int) -> Iterator[np.ndarray]:
    """L'image ramenée à cette taille, par bandes de `lines` lignes : entière, elle tiendrait mal en mémoire."""
    command = [ffmpeg, "-v", "error", "-i", str(source), "-vf", f"scale={width}:{height}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        for top in range(0, height, lines):
            count = min(lines, height - top)
            data = process.stdout.read(count * width * 3)
            if len(data) != count * width * 3:
                raise ValueError(f"photo illisible : {source}")
            yield np.frombuffer(data, np.uint8).reshape(count, width, 3)


def _write(ffmpeg: str, rgba: np.ndarray, target: Path) -> None:
    height, width = rgba.shape[:2]
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{width}x{height}", "-i", "-",
                    "-c:v", "libwebp", "-quality", str(QUALITY), str(target)], input=rgba.tobytes(), check=True)


def _mean(values: np.ndarray, size: int) -> np.ndarray:
    """La moyenne du carré de `size` pixels de côté autour de chaque pixel ; hors de l'image, ses bords continuent."""
    half = size // 2
    for axis in (0, 1):
        total = np.pad(values, [(half + 1, half) if a == axis else (0, 0) for a in (0, 1)], mode="edge").cumsum(axis, dtype=np.float64)
        n = total.shape[axis]
        values = ((total.take(range(2 * half + 1, n), axis) - total.take(range(n - 2 * half - 1), axis)) / (2 * half + 1)).astype(np.float32)
    return values


def _around(there: np.ndarray, size: int) -> np.ndarray:
    """Ce qui a l'un de ces endroits dans le carré de `size` pixels de côté qui l'entoure."""
    return _mean(there.astype(np.float32), size) > 0


def _seen(rgb: np.ndarray, m_per_px: float) -> np.ndarray:
    """Ce qui a été filmé, de 0 à 255, en s'effaçant vers ce qui ne l'a pas été."""
    hole, fade = round(HOLE_M / m_per_px), round(FADE_M / m_per_px)
    black = rgb.max(2) < BLACK
    empty = _around(_mean(black.astype(np.float32), hole) > 0.98, hole + 2)     # une ombre ou une rangée de pneus n'est pas un trou
    while (tip := black & ~empty & _around(empty, fade)).any():                 # un trou, lui, finit en pointe, plus fine qu'une ombre
        empty |= tip
    return (255 * (1 - _mean(_around(empty, fade).astype(np.float32), fade))).round().astype(np.uint8)


def _halved(rgba: np.ndarray, by: int) -> np.ndarray:
    """L'image `by` fois plus petite. Une couleur compte autant qu'elle se voit."""
    height, width = (n - n % by for n in rgba.shape[:2])
    blocks = rgba[:height, :width].astype(np.float32).reshape(height // by, by, width // by, by, 4)
    total = blocks[..., 3:].sum((1, 3))
    return np.concatenate([(blocks[..., :3] * blocks[..., 3:]).sum((1, 3)) / np.maximum(total, 1), total / by ** 2], 2).round().astype(np.uint8)


def cut_photo(source: Path, left_m: float, top_m: float, m_per_px: float, track: dict, root: Path) -> dict:
    """Prépare la photo d'un circuit et l'écrit dans circuits/<id>/. Une photo déjà là reste servie jusqu'à ce que la nouvelle
    soit entière. Les images de la nouvelle ont des chemins à elles : un navigateur qui garde les anciennes ne les mélange pas."""
    where = circuit_folder(root, track["id"])
    folder = where / PHOTO_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    folder.mkdir(parents=True)
    try:
        doc = {"computed": {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": code_version()}, "track": track,
               "pictures": _cut(source, left_m, top_m, m_per_px, folder)}
        TRACK_PHOTO.write(where, doc)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    for old in folder.parent.iterdir():
        if old != folder:
            shutil.rmtree(old, ignore_errors=True)      # une image ouverte ailleurs partira à la photo suivante
    return doc


def _cut(source: Path, left_m: float, top_m: float, m_per_px: float, folder: Path) -> list[dict]:
    """Découpe la photo en images dans `folder` ; rend leur place."""
    ffmpeg = chemin_ffmpeg()
    size = _size(ffmpeg, source)
    pictures, writing = [], []

    def at(scale: float) -> tuple[int, int]:
        return tuple(round(n * m_per_px / scale) for n in size)

    def keep(pool: ThreadPoolExecutor, name: str, pixels: np.ndarray, x: int, y: int, scale: float) -> None:
        writing.append(pool.submit(_write, ffmpeg, pixels, folder / name))
        pictures.append({"image": f"{PHOTO_DIR}/{folder.name}/{name}", "left_m": round(left_m + x * scale, 2), "top_m": round(top_m - y * scale, 2),
                         "width_m": round(pixels.shape[1] * scale, 2), "height_m": round(pixels.shape[0] * scale, 2), "m_per_px": scale})

    with ThreadPoolExecutor(ENCODERS) as pool:
        width, height = at(MASK_M)
        rgb = next(_bands(ffmpeg, source, width, height, height))
        seen = _seen(rgb, MASK_M)
        keep(pool, "whole.webp", _halved(np.dstack([rgb, seen]), round(WHOLE_M / MASK_M)), 0, 0, WHOLE_M)
        for scale in (s for s in CLOSE_M if s >= 0.99 * m_per_px or s == CLOSE_M[0]):
            width, height = at(scale)
            rows, columns = ((np.arange(n) * scale / MASK_M).astype(int) for n in (height, width))
            for row, band in enumerate(_bands(ffmpeg, source, width, height, TILE_PX)):
                y = row * TILE_PX
                alpha = seen[np.minimum(rows[y:y + TILE_PX], seen.shape[0] - 1)][:, np.minimum(columns, seen.shape[1] - 1)]
                for column, x in enumerate(range(0, width, TILE_PX)):
                    if alpha[:, x:x + TILE_PX].any():
                        tile = np.dstack([band[:, x:x + TILE_PX], alpha[:, x:x + TILE_PX]])
                        keep(pool, f"{round(scale * 100)}-{row}-{column}.webp", tile, x, y, scale)
        for one in writing:
            one.result()
    return pictures


def _size(ffmpeg: str, source: Path) -> tuple[int, int]:
    """Largeur et hauteur de l'image."""
    found = subprocess.run([ffmpeg, "-hide_banner", "-i", str(source)], capture_output=True, text=True, errors="replace").stderr
    size = re.search(r"Video:.* (\d+)x(\d+)\b", found)
    if not size:
        raise ValueError(f"photo illisible : {source}")
    return int(size[1]), int(size[2])


def main(argv=None) -> int:
    source, place, folder = (Path(a) for a in (argv if argv is not None else sys.argv[1:]))
    where = json.loads(place.read_text(encoding="utf-8"))
    track = DRIVEN_LAP.load(folder)["track"]
    doc = cut_photo(source, where["left_m"], where["top_m"], where["m_per_px"], track, folder.resolve().parent.parent)
    print(f"{track['name']} : {len(doc['pictures'])} images.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
