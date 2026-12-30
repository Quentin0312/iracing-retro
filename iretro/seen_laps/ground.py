"""La place d'une voiture, lue dans le sol qui défile sous elle.

La caméra l'accompagne à sa verticale : le centre de l'image est l'endroit où elle roule. Posée sur l'image d'un de mes tours
prise au même endroit, celle d'une autre voiture dit de combien elle roule à côté de moi, qui sais où j'étais. Rien n'est propre au
circuit, ni à la voiture. Sur un tour dont je connais la vérité : 3 mm d'écart médian (30/12/2026).

Sous un arbre ou un pont, ou quand elle roule trop loin de ma ligne pour que les deux images aient assez de sol en commun, le
défilement d'une image à la suivante fait le lien.
"""
from __future__ import annotations

import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .film import images

WIDTH, HEIGHT = 960, 540                # les images sont lues à moitié de leur finesse
CENTRE = np.array([(WIDTH - 1) / 2, (HEIGHT - 1) / 2])
GRAIN_PX = 6                            # seul le grain du sol compte : plus large, c'est de l'ombre ou de la lumière
CAR_M, EDGE_M, SHADOW_M = (2.35, 1.0), 0.35, 0.75       # demi-longueur et demi-largeur d'une voiture ; sa marge ; son ombre, de côté
LARGE, SMALL, FINE, THIN = (70, 130), (50, 100), (40, 70), (24, 48)          # carrés de sol : demi-côté, et leur espacement
FINE_REACH = 5
FAINT = 0.05                            # en dessous, un carré ne se ressemble pas
SAME_PX, CLOSE_PX = 2.5, 1.2            # deux carrés bougent ensemble, grossièrement puis finement
CLEAR = 0.75                            # accord des carrés : inutile de chercher ailleurs
FEW = 5                                 # carrés : un déplacement que moins de carrés soutiennent vaut moins
ENOUGH = 8                              # carrés fins d'accord, en plus des deux premiers : au-delà, le nombre n'ajoute rien
# D'une image du film à la suivante, le jeu en a affiché une ou deux, d'une durée inégale, et une image oubliée en fait un grand pas : ce
# que le replay a avancé, en images, du plus au moins courant. Rien n'est laissé entre deux : une valeur oubliée ferait prendre pour bon
# un faux déplacement.
STEPS = (1.13, 0.565, 0.85, 1.41, 1.7, 1.98, 2.26, 0.28, 0.0)
SHORT, SHORTS = 0.4, 2                  # un pas si court (les deux derniers) est celui du sol si presque tout le dit : une voiture qui en
                                        # suit une autre au même pas ne bouge pas dans l'image, et le bord de la piste non plus
STEP_REACH, STEP_REACH_PX = 0.12, 4
WIDER = 6                               # pixels de plus, tant que la direction de la voiture n'est pas connue
NEAR_REACH_PX, FAR_REACH_PX = 10, 40
SURE = 0.35                             # confiance : en dessous, rien n'est lu
PATIENCE = 10                           # images perdues entre deux recherches partout
SEARCH_PART = 0.12                      # part de sol commun, au moins, pour comparer deux images entières


@dataclass(frozen=True)
class Under:
    """Un film à la verticale d'une voiture : ses images qui servent, l'angle de la voiture dans chacune, et son avancement."""
    video: Path
    frame: np.ndarray           # images de la vidéo, qui se suivent
    angle: np.ndarray
    x: np.ndarray               # avancement que donne le SDK, en mètres
    step: np.ndarray            # (images, 2) pixels : déplacement attendu du sol depuis l'image d'avant, si elle suivait la piste
    shown: np.ndarray           # la voiture y est visible ; sinon ce qui défile est un arbre ou un pont, pas le sol


@dataclass(frozen=True)
class Laid:
    """Ce qui a été lu à chaque image ; NaN là où rien ne l'a été."""
    step: np.ndarray            # (images, 2) pixels : déplacement du sol depuis l'image d'avant
    beside: np.ndarray          # (images, 2) pixels : déplacement du sol depuis l'image de référence
    against: np.ndarray         # le rang de cette image de référence
    trust: np.ndarray           # 0 à 1 : part des carrés de sol qui s'accordent, moins s'ils sont peu nombreux


def compass(angle_of_east: float) -> np.ndarray:
    """La matrice qui passe de mètres vers l'est et vers le nord aux axes de l'image, et retour : c'est la même."""
    c, s = math.cos(angle_of_east), math.sin(angle_of_east)
    return np.array([[c, s], [s, -c]])


def _grain(image: np.ndarray) -> np.ndarray:
    grey = cv2.resize(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA).astype(np.float32)
    return grey - cv2.GaussianBlur(grey, (0, 0), GRAIN_PX)


def _on_car(at: np.ndarray, half: int, angle: float, px_per_m: float, shadow: float = SHADOW_M) -> np.ndarray:
    """Ces carrés, placés depuis le centre de l'image, touchent-ils la voiture ou son ombre ?"""
    c, s = math.cos(angle), math.sin(angle)
    along, aside = np.abs(at @ (c, s)), np.abs(at @ (-s, c))
    more = half * (abs(c) + abs(s))
    return (along < (CAR_M[0] + EDGE_M) * px_per_m + more) & (aside < (CAR_M[1] + EDGE_M + shadow) * px_per_m + more)


def _between(a: float, b: float, c: float) -> float:
    """Le sommet de la parabole qui passe par trois valeurs voisines, celle du milieu étant la plus haute."""
    curve = a - 2 * b + c
    return 0.5 * (a - c) / curve if curve < -1e-9 else 0.0


def _spread(reach: float, spacing: float) -> np.ndarray:
    count = int(reach // spacing)
    return np.linspace(-reach, reach, 2 * count + 1) if count else np.zeros(1)


def _patches(first, second, move, angles, px_per_m: float, kind, reach: int) -> np.ndarray:
    """Une ligne par carré de sol vu dans les deux images : son milieu, de combien il a bougé, sa ressemblance. `move` : le
    déplacement attendu. Le milieu entre ses deux places : c'est là qu'une route en pente ne fausse rien."""
    half, spacing = kind
    room = np.array([WIDTH, HEIGHT]) / 2 - half - reach - np.abs(move) / 2 - 2
    if room.min() < 0:
        return np.zeros((0, 5))
    at = np.stack(np.meshgrid(_spread(room[0], spacing), _spread(room[1], spacing)), -1).reshape(-1, 2)
    for shadow in (SHADOW_M, 0.0):          # l'ombre bouge avec la voiture ; quand l'autre est loin de côté, elle ne trompe plus
        free = ~(_on_car(at - move / 2, half, angles[0], px_per_m, shadow) | _on_car(at + move / 2, half, angles[1], px_per_m, shadow))
        if free.sum() >= ENOUGH:
            break
    out = []
    for middle in at[free]:
        x, y = np.round(CENTRE + middle - move / 2).astype(int)
        i, j = np.round(np.array([x, y]) + move).astype(int)
        patch = first[y - half:y + half + 1, x - half:x + half + 1]
        around = second[j - half - reach:j + half + reach + 1, i - half - reach:i + half + reach + 1]
        if patch.shape != (2 * half + 1,) * 2 or around.shape != (2 * (half + reach) + 1,) * 2:
            continue
        alike = cv2.matchTemplate(around, patch, cv2.TM_CCOEFF_NORMED)
        _, best, _, (p, q) = cv2.minMaxLoc(alike)
        if best > FAINT and 0 < p < 2 * reach and 0 < q < 2 * reach:
            du = i - x + p - reach + _between(*alike[q, p - 1:p + 2])
            dv = j - y + q - reach + _between(*alike[q - 1:q + 2, p])
            out.append((x + du / 2 - CENTRE[0], y + dv / 2 - CENTRE[1], du, dv, best))
    return np.array(out).reshape(-1, 5)


def _most(first, second, move, angles, px_per_m: float, kinds, reach: int, wanted: int) -> np.ndarray:
    """Les carrés les plus grands dont au moins `wanted` tiennent dans ce que les deux images ont en commun."""
    for kind in kinds:
        patches = _patches(first, second, move, angles, px_per_m, kind, reach)
        if len(patches) >= wanted:
            break
    return patches


def _together(patches: np.ndarray) -> tuple[np.ndarray, float]:
    """Le déplacement sur lequel le plus de carrés s'accordent. Un bord de piste se ressemble tout du long : seul l'accord de tous
    départage deux déplacements."""
    if len(patches) < 2:
        return np.zeros(2), 0.0
    moves, likeness = patches[:, 2:4], patches[:, 4]
    same = np.linalg.norm(moves[:, None] - moves[None], axis=2) < SAME_PX
    score = (same * likeness).sum(1) / max(len(patches), FEW)
    best = int(score.argmax())
    return np.median(moves[same[best]], axis=0), float(score[best]) if same[best].sum() > 1 else 0.0


def _at_centre(patches: np.ndarray) -> tuple[np.ndarray, float] | None:
    """(déplacement au centre de l'image, confiance). Il change un peu d'un bord à l'autre : la route n'est pas toujours à plat."""
    if len(patches) < 5:
        return None
    moves, likeness = patches[:, 2:4], patches[:, 4]
    basis = np.c_[np.ones(len(patches)), patches[:, :2] / (WIDTH / 2)]
    held = np.diag([0, 0.15, 0.15])         # sans carrés de part et d'autre, pas de pente inventée
    kept = (np.linalg.norm(moves - np.median(moves, 0), axis=1) < 5 * CLOSE_PX) * likeness ** 2
    for _ in range(6):
        if (kept > 0).sum() < 5:
            return None
        fit = np.linalg.solve(basis.T @ (kept[:, None] * basis) + held, basis.T @ (kept[:, None] * moves))
        error = np.linalg.norm(moves - basis @ fit, axis=1)
        usual = max(0.25, 1.48 * float(np.median(error[kept > 0])))
        kept = likeness ** 2 / (1 + (error / (2 * usual)) ** 2) * (error < max(CLOSE_PX, 4 * usual))
    agree = error < max(CLOSE_PX / 2, 3 * usual)
    return fit[0], float(agree.mean()) * min(1.0, (agree.sum() - 2) / ENOUGH)


def _moved(first, second, expected, angles, px_per_m: float, reach: int) -> tuple[np.ndarray, float] | None:
    """(déplacement du sol de la première image à la seconde, confiance), cherché autour de chacun des déplacements attendus. None
    s'il ne se lit pas."""
    best, most = None, 0.0
    for move in expected:
        found, agreed = _together(_most(first, second, move, angles, px_per_m, (LARGE, SMALL, THIN), reach, 2))
        if agreed > most:
            best, most = found, agreed
        if most > CLEAR:
            break
    read = None if best is None else _at_centre(_most(first, second, best, angles, px_per_m, (FINE, THIN), FINE_REACH, ENOUGH + 2))
    return read if read and read[1] >= SURE else None


def _ground_only(angle: float, px_per_m: float) -> np.ndarray:
    """1 là où l'image montre le sol, 0 sur la voiture et son ombre."""
    v, u = np.mgrid[:HEIGHT, :WIDTH]
    at = np.stack([u, v], -1).reshape(-1, 2) - CENTRE
    return (~_on_car(at, 0, angle, px_per_m)).reshape(HEIGHT, WIDTH).astype(np.float32)


def _anywhere(first, second, angles, px_per_m: float) -> np.ndarray:
    """Le déplacement du sol de la première image à la seconde, cherché partout : leur corrélation, là où toutes deux montrent
    le sol."""
    shape = 2 * HEIGHT, 2 * WIDTH
    shown = [_ground_only(a, px_per_m) for a in angles]
    even = [g / (np.sqrt(cv2.GaussianBlur(g * g, (0, 0), 10)) + 2) * m for g, m in zip((first, second), shown)]
    (a, b), (m, n) = ([np.fft.rfft2(i, shape) for i in pair] for pair in (even, shown))
    aa, bb = (np.fft.rfft2(i * i, shape) for i in even)

    def shifted(p, q):
        return np.fft.irfft2(np.conj(p) * q, shape)

    common = np.maximum(shifted(m, n), 1e-3)
    sum_a, sum_b = shifted(a, n), shifted(m, b)
    spread = (shifted(aa, n) - sum_a ** 2 / common) * (shifted(m, bb) - sum_b ** 2 / common)
    alike = (shifted(a, b) - sum_a * sum_b / common) / np.sqrt(np.maximum(spread, 1e-3))
    alike[common < SEARCH_PART * shown[0].sum()] = -1
    v, u = np.unravel_index(int(alike.argmax()), shape)
    return np.array([u - shape[1] if u > shape[1] / 2 else u, v - shape[0] if v > shape[0] / 2 else v], float)


class _Reference:
    """Les images de mon tour, lues dans l'ordre à mesure qu'il en faut."""

    def __init__(self, under: Under, first: int, last: int):
        self._images = enumerate(images(under.video, int(under.frame[first]), int(under.frame[last]) + 1), first)
        self._rank, self._ground = -1, None

    def at(self, rank: int) -> np.ndarray | None:
        while self._rank < rank:
            self._rank, image = next(self._images, (rank, None))
            if self._rank == rank:
                self._ground = None if image is None else _grain(image)
        return self._ground


def _turned(move: np.ndarray, angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([c * move[0] - s * move[1], s * move[0] + c * move[1]])


class _Scroll:
    """Le défilement, d'une image à la suivante. La voiture ne suit pas tout à fait la piste : l'écart de direction se retient."""

    def __init__(self, px_per_m: float):
        self._px_per_m, self._aside, self._known = px_per_m, 0.0, False

    def read(self, before, now, expected: np.ndarray, angles) -> tuple[np.ndarray, bool]:
        """(déplacement du sol, lu ou seulement attendu)"""
        length = float(np.hypot(*expected))
        reach = max(8, int(STEP_REACH * length) + STEP_REACH_PX) + (0 if self._known else WIDER)
        likely = _turned(expected, self._aside)
        moved = _moved(before, now, [likely * s for s in STEPS], angles, self._px_per_m, reach)
        if moved and np.hypot(*moved[0]) < SHORT * length and moved[1] < CLEAR:
            moved = _moved(before, now, [likely * s for s in STEPS[:-SHORTS]], angles, self._px_per_m, reach)
        if moved is None:
            return likely, False
        step, _ = moved
        if np.hypot(*step) > length / 3:
            aside = math.atan2(expected[0] * step[1] - expected[1] * step[0], expected @ step)
            self._aside, self._known = (self._aside + aside) / 2 if self._known else aside, True
        return step, True


def _nearest(reference: Under, x: np.ndarray) -> np.ndarray:
    """L'image de mon tour prise à chacun de ces avancements."""
    return np.clip(np.searchsorted(reference.x, x), 0, len(reference.x) - 1)


def _lay_part(under: Under, part: range, reference: Under, places, known: np.ndarray, px_per_m: float) -> list[tuple]:
    """(rang, déplacement depuis la référence, rang de la référence, confiance) des images d'un morceau du film qui se posent sur ma
    référence à la place `known`, connue à quelques centimètres près."""
    cv2.setNumThreads(1)
    ranks, rows = _nearest(reference, under.x[part.start:part.stop]), []
    mine = _Reference(reference, int(ranks[0]), int(ranks[-1]))
    for k, rank, image in zip(part, map(int, ranks), images(under.video, int(under.frame[part.start]), int(under.frame[part.stop - 1]) + 1)):
        if under.shown[k] and reference.shown[rank]:
            found = _moved(mine.at(rank), _grain(image), [places[rank] - known[k]], (reference.angle[rank], under.angle[k]), px_per_m, NEAR_REACH_PX)
            if found:
                rows.append((k, found[0], rank, found[1]))
    return rows


def _read_part(under: Under, part: range, reference: Under | None, places, px_per_m: float) -> list[tuple]:
    """(rang, déplacement depuis l'image d'avant, depuis la référence, rang de la référence, confiance) de chaque image d'un morceau
    du film. `places` : où mes images de référence ont été prises, en pixels du sol."""
    cv2.setNumThreads(1)
    nothing = np.full(2, np.nan)
    ranks = None if reference is None else _nearest(reference, under.x[part.start:part.stop])
    mine = None if reference is None else _Reference(reference, int(ranks[0]), int(ranks[-1]))
    scroll, before, here, lost, rows = _Scroll(px_per_m), None, None, 0, []
    first, last = int(under.frame[part.start]) - 1, int(under.frame[part.stop - 1]) + 1
    for k, image in zip(range(part.start - 1, part.stop), images(under.video, first, last)):
        ground = _grain(image)
        if before is None:
            before = ground
            continue
        step, read = scroll.read(before, ground, under.step[k], under.angle[k - 1:k + 1]) if under.shown[k - 1:k + 1].all() else (under.step[k], False)
        before, here = ground, None if here is None else here - step
        beside, rank, trust = nothing, -1, 0.0
        if mine is not None:
            rank = int(ranks[k - part.start])
            other = mine.at(rank) if under.shown[k] and reference.shown[rank] else None
            found, angles = None, (reference.angle[rank], under.angle[k])
            for reach in (NEAR_REACH_PX, FAR_REACH_PX) if other is not None and here is not None else ():
                found = found or _moved(other, ground, [places[rank] - here], angles, px_per_m, reach)
            if other is not None and found is None and (here is None or lost and lost % PATIENCE == 0):
                found = _moved(other, ground, [_anywhere(other, ground, angles, px_per_m)], angles, px_per_m, NEAR_REACH_PX)
            if found is None:
                lost += 1
            else:
                (beside, trust), lost = found, 0
                here = places[rank] - beside
        rows.append((k, step if read else nothing, beside, rank, trust))
    return rows


def _read(under: Under, reference: Under | None, places, px_per_m: float, workers: int) -> Laid:
    count = len(under.frame)
    out = Laid(np.full((count, 2), np.nan), np.full((count, 2), np.nan), np.full(count, -1), np.zeros(count))
    parts = [range(p[0], p[-1] + 1) for p in np.array_split(np.arange(1, count), workers * 2) if len(p)]
    with ProcessPoolExecutor(workers) as pool:
        for done in [pool.submit(_read_part, under, part, reference, places, px_per_m) for part in parts]:
            for k, step, beside, rank, trust in done.result():
                out.step[k], out.beside[k], out.against[k], out.trust[k] = step, beside, rank, trust
    return out


def scroll(under: Under, px_per_m: float, workers: int) -> np.ndarray:
    """De combien le sol a bougé depuis l'image d'avant, en pixels, à chaque image ; NaN là où il ne se lit pas."""
    return _read(under, None, None, px_per_m, workers).step


def lay(under: Under, reference: Under, places: np.ndarray, px_per_m: float, workers: int) -> Laid:
    """Chaque image posée sur celle de mon tour prise au même avancement. `places` : où mes images ont été prises, dans les axes de
    l'image et en pixels du sol."""
    return _read(under, reference, places, px_per_m, workers)


def lay_again(under: Under, reference: Under, places: np.ndarray, laid: Laid, known: np.ndarray, missing: np.ndarray, px_per_m: float,
              workers: int) -> Laid:
    """Les images `missing` posées une seconde fois, maintenant que leur place est à peu près connue : `known`, en pixels du sol."""
    out = Laid(laid.step, laid.beside.copy(), laid.against.copy(), np.where(missing, 0.0, laid.trust))
    ranks = np.flatnonzero(missing)
    runs = np.split(ranks, np.flatnonzero(np.diff(ranks) > 1) + 1) if len(ranks) else []
    with ProcessPoolExecutor(workers) as pool:
        for done in [pool.submit(_lay_part, under, range(run[0], run[-1] + 1), reference, places, known, px_per_m) for run in runs]:
            for k, beside, rank, trust in done.result():
                out.beside[k], out.against[k], out.trust[k] = beside, rank, trust
    return out
