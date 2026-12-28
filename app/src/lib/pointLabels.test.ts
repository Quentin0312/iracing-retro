import { describe, expect, it } from 'vitest';
import { labelSizes } from '@/components/PointLabel';
import { LABEL_GAP, lengthInside, placePointLabels, type Box, type LabelRequest, type Segment } from './pointLabels';

const label = (id: string, x: number, y: number, more: Partial<LabelRequest> = {}): LabelRequest => ({
  id,
  x,
  y,
  side: 'above',
  sizes: [{ width: 40, height: 15 }],
  ...more,
});
const place = (requests: LabelRequest[], { lines = [], left = 0, right = 1000 }: { lines?: Segment[]; left?: number; right?: number } = {}) =>
  placePointLabels(requests, { lines, dots: requests.map(({ x, y }) => ({ x, y })), left, right });
const meet = (a: Box, b: Box) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

describe('étiquettes à côté des points d’un graphique', () => {
  it('se pose au plus près de son point, de son côté', () => {
    expect(place([label('a', 100, 50)])).toMatchObject([{ id: 'a', size: 0, box: { x0: 80, x1: 120, y0: 50 - LABEL_GAP - 15, y1: 50 - LABEL_GAP } }]);
    expect(place([label('a', 100, 50, { side: 'below' })])[0]?.box).toEqual({ x0: 80, x1: 120, y0: 50 + LABEL_GAP, y1: 50 + LABEL_GAP + 15 });
  });

  it('reste entre les bords', () => {
    const [first, last] = place([label('a', 5, 50), label('b', 195, 50)], { right: 200 });
    expect(first?.box.x0).toBe(0);
    expect(last?.box.x1).toBe(200);
  });

  it('s’écarte de la courbe qui la traverserait', () => {
    // La courbe monte à gauche du point : l'étiquette passe à droite.
    const climb: Segment = [{ x: 60, y: -50 }, { x: 100, y: 50 }];
    const [placed] = place([label('a', 100, 50)], { lines: [climb, [{ x: 100, y: 50 }, { x: 160, y: 50 }]] });
    expect(placed && lengthInside(climb, placed.box)).toBeLessThan(5);
    expect(placed?.box.x0).toBeGreaterThan(80);
  });

  it('ne recouvre jamais une autre étiquette ni un point, même serrée', () => {
    const requests = Array.from({ length: 30 }, (_, i) => label(`p${i}`, 20 + i * 14, 100 + 30 * Math.sin(i), { side: i % 3 === 0 ? 'below' : 'above' }));
    const placed = place(requests, { right: 440 });
    expect(placed.length).toBeGreaterThan(8);
    for (const [i, one] of placed.entries()) {
      expect(placed.slice(i + 1).filter((other) => meet(one.box, other.box))).toEqual([]);
      expect(requests.filter(({ x, y }) => meet(one.box, { x0: x - 4, x1: x + 4, y0: y - 4, y1: y + 4 }))).toEqual([]);
    }
  });

  it('se réduit, puis renonce, quand la place manque ; la première demandée garde la sienne', () => {
    const sizes = [{ width: 60, height: 30 }, { width: 24, height: 15 }];
    const [a, b, ...others] = place([label('a', 100, 50, { sizes }), label('b', 140, 50, { sizes }), label('c', 115, 50, { sizes })], { left: 70, right: 160 });
    expect(a).toMatchObject({ id: 'a', size: 0 });
    expect(b).toMatchObject({ id: 'b', size: 1 });
    expect(others).toEqual([]);
  });

  it('perd d’abord ses mots, puis son signe : l’écart reste le dernier', () => {
    const contact = { value: '+2,6', text: 'contact', sign: { shape: 'attack' } } as const;
    expect(labelSizes(contact, false).map((size) => size.height)).toEqual([30, 15, 15]);
    expect(labelSizes(contact, true).map((size) => size.height)).toEqual([45, 30, 15]); // points serrés : le signe au-dessus du chiffre
    expect(labelSizes({ sign: { shape: 'attack' } }, false)).toHaveLength(1);
    expect(labelSizes({}, false)).toEqual([]);
  });

  it('mesure la part d’un trait dans une boîte', () => {
    const box = { x0: 0, y0: 0, x1: 10, y1: 10 };
    expect(lengthInside([{ x: -5, y: 5 }, { x: 20, y: 5 }], box)).toBe(10);
    expect(lengthInside([{ x: 5, y: 5 }, { x: 5, y: 7 }], box)).toBe(2);
    expect(lengthInside([{ x: -5, y: 12 }, { x: 20, y: 12 }], box)).toBe(0);
  });
});
