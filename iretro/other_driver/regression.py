"""Régression apprise sur mes séances : une couche tirée au hasard, puis des moindres carrés régularisés.

Aussi précise ici que des arbres de décision, avec numpy seul : une seule résolution donne toutes les sorties à la fois.
La moyenne de plusieurs tirages dépend moins du hasard de chacun ; ils sont toujours les mêmes, donc le même apprentissage
rend les mêmes nombres.
"""
from __future__ import annotations

import numpy as np

BLOCK = 20_000          # lignes traitées à la fois
CLIP = 4.0              # une entrée ne compte pas au-delà de 4 écarts types : une image aberrante ne dérègle rien


class Regression:
    """`units` : largeur de la couche ; `spread` : force des mélanges ; `ridge` : régularisation ; `draws` : tirages moyennés ;
    `robust` : refaire une fois l'apprentissage en écoutant moins les exemples mal prédits."""

    def __init__(self, units: int, spread: float, ridge: float, draws: int = 1, robust: bool = False):
        self.units, self.spread, self.ridge, self.draws, self.robust = units, spread, ridge, draws, robust

    def fit(self, inputs: np.ndarray, targets: np.ndarray, weights: np.ndarray | None = None) -> "Regression":
        targets = np.asarray(targets, float).reshape(len(inputs), -1)
        weights = np.ones(len(inputs)) if weights is None else weights
        self.mean, spread = inputs.mean(0), inputs.std(0)
        self.scale = np.where(spread < 1e-6, np.inf, spread)        # une entrée jamais vue bouger ne compte pas
        self.layers = [self._draw(np.random.default_rng(k), inputs.shape[1]) for k in range(self.draws)]
        self._solve(inputs, targets, weights)
        if self.robust:
            error = np.abs(targets - self.predict(inputs))[:, 0]
            self._solve(inputs, targets, weights / (1 + (error / (3 * np.median(error) + 1e-9)) ** 2))
        return self

    def _draw(self, draw: np.random.Generator, size: int) -> tuple[np.ndarray, np.ndarray]:
        return (draw.normal(0, self.spread / np.sqrt(size), (size, self.units)).astype(np.float32),
                draw.uniform(-1.5, 1.5, self.units).astype(np.float32))

    def _through(self, inputs: np.ndarray, layer: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
        """Ce qui est combiné : une constante, les entrées, et la couche."""
        mix, bias = layer
        z = np.clip((inputs - self.mean) / self.scale, -CLIP, CLIP).astype(np.float32)
        return np.concatenate([np.ones((len(z), 1), np.float32), z, np.tanh(z @ mix + bias)], axis=1)

    def _solve(self, inputs: np.ndarray, targets: np.ndarray, weights: np.ndarray) -> None:
        size = 1 + inputs.shape[1] + self.units
        self.solutions = []
        for layer in self.layers:
            square, cross = np.zeros((size, size)), np.zeros((size, targets.shape[1]))
            for i in range(0, len(inputs), BLOCK):
                w = np.sqrt(weights[i:i + BLOCK, None]).astype(np.float32)
                combined = self._through(inputs[i:i + BLOCK], layer) * w
                square += combined.T @ combined
                cross += combined.T @ (targets[i:i + BLOCK] * w).astype(np.float32)
            square[np.arange(1, size), np.arange(1, size)] += self.ridge * weights.sum()      # la constante n'est pas freinée
            self.solutions.append(np.linalg.solve(square, cross))

    def predict(self, inputs: np.ndarray) -> np.ndarray:
        """Une colonne par sortie apprise."""
        blocks = [inputs[i:i + BLOCK] for i in range(0, max(len(inputs), 1), BLOCK)]
        return np.concatenate([sum(self._through(b, layer) @ solution for layer, solution in zip(self.layers, self.solutions))
                               for b in blocks]) / self.draws
