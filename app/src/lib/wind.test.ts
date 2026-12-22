import { describe, expect, it } from 'vitest';
import { windField } from './wind';

// Un carré de 200 m, un point tous les 10 m.
const side = Array.from({ length: 21 }, (_, i) => i * 10);
const square = [...side.map((v) => [0, v, 0]), ...side.map((v) => [0, 200, v]), ...side.map((v) => [0, v, 200]), ...side.map((v) => [0, 0, v])];

describe('windField', () => {
  it('va à l’opposé d’où vient le vent, le nord en haut', () => {
    const north = windField(square, 0, 1);
    expect(north.ux).toBeCloseTo(0);
    expect(north.uy).toBeCloseTo(1); // du nord : vers le bas de l'écran
    expect(windField(square, 270, 1).ux).toBeCloseTo(1); // d'ouest : vers la droite
  });

  it('fait dépasser chaque flèche de la piste, des deux côtés', () => {
    const { streams } = windField(square, 270, 1);
    expect(streams).toHaveLength(5);
    for (const stream of streams) {
      expect(stream.tail).toBeCloseTo(-26);
      expect(stream.tip).toBeCloseTo(234);
    }
  });

  it('décale une flèche qui toucherait un obstacle, sans bouger les autres', () => {
    const free = windField(square, 270, 1).streams;
    const { streams } = windField(square, 270, 1, [{ x: 225, y: -100, r: 10 }]); // sur la flèche du milieu
    expect(Math.abs((streams[2]?.across ?? 0) + 100)).toBeGreaterThanOrEqual(15.5);
    expect([0, 1, 3, 4].map((i) => streams[i]?.across)).toEqual([0, 1, 3, 4].map((i) => free[i]?.across));
  });

  it('ne dessine rien sans tracé', () => {
    expect(windField([], 90, 1).streams).toEqual([]);
  });
});
