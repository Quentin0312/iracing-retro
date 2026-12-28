"""Polynôme glissant (Savitzky-Golay) : lisser une voie, ou en prendre la dérivée, sans décaler les gestes dans le temps."""
from __future__ import annotations

import math

import numpy as np


def odd(width: float) -> int:
    """La largeur impaire la plus proche, 3 au moins : un polynôme glissant a un point au centre."""
    return max(3, 2 * int(width // 2) + 1)


def polynomial(values: np.ndarray, width: int, order: int, derivative: int = 0, step: float = 1.0, loop: bool = False) -> np.ndarray:
    """Valeur ou dérivée, à chaque point, du polynôme d'ordre `order` ajusté sur les `width` points autour de lui.

    `loop` : la voie fait le tour du circuit, son début suit sa fin. Sinon elle est prolongée en gardant sa pente."""
    half = width // 2
    basis = np.vander(np.arange(-half, half + 1), order + 1, increasing=True)
    kernel = np.linalg.pinv(basis)[derivative] * math.factorial(derivative) / step ** derivative
    columns = values.reshape(len(values), -1)
    around = {"mode": "wrap"} if loop else {"mode": "reflect", "reflect_type": "odd"}
    padded = np.pad(columns, ((half, half), (0, 0)), **around)
    out = np.stack([np.convolve(c, kernel[::-1], "valid") for c in padded.T], axis=1)
    return out.reshape(values.shape)


def shifted(values: np.ndarray, frames: int) -> np.ndarray:
    """La voie `frames` images plus tard (plus tôt si négatif), prolongée par sa dernière valeur connue."""
    index = np.clip(np.arange(len(values)) + frames, 0, len(values) - 1)
    return values[index]


def runs(test: np.ndarray, at_least: int) -> list[tuple[int, int]]:
    """Les suites (début, fin exclue) d'au moins `at_least` images où `test` est vrai."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], test.astype(np.int8), [0]])))
    return [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2]) if b - a >= at_least]
