import { describe, expect, it } from 'vitest';
import { segmentNear } from './labelLayout';
import { fromScreen, picturesOf, placeBubbles, placeTip, ribbon, smoothLoop, toScreen, viewBetween, viewOf, type Leader, type Size } from './mapView';

const size: Size = { width: 800, height: 400 };
const corners = [
  { x: -100, y: -20 },
  { x: 300, y: 80 },
];

describe('la vue du circuit', () => {
  it('fait tenir tous les points, marge comprise, sans déformer', () => {
    const view = viewOf(corners, size, 50);
    const [a, b] = corners.map((p) => toScreen(view, size, p));
    expect(a?.x).toBeCloseTo(50);
    expect(b?.x).toBeCloseTo(750);
    expect(((a?.y ?? 0) + (b?.y ?? 0)) / 2).toBeCloseTo(200);
    expect(fromScreen(view, size, { x: 50, y: a?.y ?? 0 })).toMatchObject({ x: expect.closeTo(-100, 6) as number, y: expect.closeTo(-20, 6) as number });
  });

  it('ne s’approche pas plus que demandé', () => {
    expect(viewOf([{ x: 0, y: 0 }, { x: 1, y: 1 }], size, 0, 0.12).scale).toBe(0.12);
  });

  it('en s’approchant, garde à l’image ce qu’on va regarder', () => {
    const [far, near] = [{ x: 0, y: 0, scale: 2 }, { x: 500, y: 100, scale: 0.2 }];
    expect(viewBetween(far, near, 0)).toEqual(far);
    expect(viewBetween(far, near, 1)).toMatchObject({ x: expect.closeTo(500, 6) as number, scale: expect.closeTo(0.2, 6) as number });
    for (let share = 0; share <= 1; share += 0.1) {
      const seen = toScreen(viewBetween(far, near, share), size, near);
      expect(seen.x).toBeGreaterThanOrEqual(size.width / 2 - 1);
      expect(seen.x).toBeLessThanOrEqual(size.width);
    }
  });
});

describe('la photo du circuit', () => {
  const picture = (m_per_px: number, left_m: number, width_m: number) => ({ path: `${m_per_px}@${left_m}`, left_m, top_m: 100, width_m, height_m: 200, m_per_px });
  const pictures = [picture(0.1, -100, 100), picture(0.1, 0, 100), picture(0.1, 100, 100), picture(0.2, -100, 200), picture(0.2, 100, 200), picture(0.8, -400, 800)];
  const shown = (scale: number, density = 1) => picturesOf(pictures, { x: 50, y: 0, scale }, size, density).map(({ path }) => path);

  it('ne charge que ce qu’on voit, et rien de plus fin que l’écran', () => {
    expect(shown(1.2)).toEqual(['0.8@-400']);
    expect(shown(0.24)).toEqual(['0.8@-400', '0.2@-100', '0.2@100']);
    expect(shown(0.17)).toEqual(['0.8@-400', '0.2@-100', '0.2@100']); // à peine agrandie
    expect(shown(0.12)).toEqual(['0.8@-400', '0.2@-100', '0.1@0']); // 96 m de large : un seul morceau de 100 m
  });

  it('va chercher plus fin sur un écran plus fin, jusqu’à ce qui existe', () => {
    expect(shown(1.2, 2)).toEqual(['0.8@-400', '0.2@-100', '0.2@100']);
    expect(shown(0.05, 2)).toEqual(['0.8@-400', '0.2@-100', '0.1@0']);
  });
});

describe('les traits', () => {
  it('l’épaisseur suit la pédale, de part et d’autre de la trajectoire', () => {
    const nodes = [0, 1].map((pressure) => ({ x: pressure * 10, y: 5, heading: { x: 1, y: 0 }, pressure }));
    expect(ribbon(nodes, (p) => p, (pressure) => 2 + 4 * (pressure ?? 0))).toBe('M0.0 4.0L10.0 2.0L10.0 8.0L0.0 6.0Z');
  });

  it('un bord de piste se ferme sans angle', () => {
    expect(smoothLoop([{ x: 0, y: 0 }, { x: 10, y: 0 }])).toBe('');
    expect(smoothLoop([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 10 }])).toBe('M5.0 5.0Q0.0 0.0 5.0 0.0Q10.0 0.0 10.0 5.0Q10.0 10.0 5.0 5.0Z');
  });
});

describe('ce qui se pose à côté', () => {
  const line = Array.from({ length: 81 }, (_, i) => ({ x: i * 10, y: 200 }));
  const heading = { x: 1, y: 0 };

  it('une bulle ne couvre ni la trajectoire, ni une autre bulle, ni un nom', () => {
    const marks = [100, 104, 108, 400].map((x) => ({ id: String(x), at: { x, y: 200 }, heading }));
    const box = { x: 400, y: 178, halfWidth: 30, halfHeight: 9 };
    const placed = placeBubbles(marks, { line, boxes: [box], size, radius: 9, clear: 6 });
    expect(placed.map(({ id }) => id)).toEqual(['100', '104', '108', '400']);
    placed.forEach((a, i) => {
      expect(Math.abs(a.y - 200)).toBeGreaterThanOrEqual(15);
      placed.slice(i + 1).forEach((b) => expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThanOrEqual(20));
    });
    expect(placed.at(-1)?.y).toBeGreaterThan(200); // le nom est au-dessus
  });

  it('une bulle s’écarte du trait d’un nom', () => {
    const at = { x: 400, y: 200 };
    const place = (links: Leader[]) => placeBubbles([{ id: 'a', at, heading }], { line, boxes: [], links, size, radius: 9, clear: 6 })[0] ?? at;
    const there = place([]);
    const link = { x1: there.x, y1: there.y - 40, x2: there.x, y2: there.y + 40 }; // il passe là où elle se serait posée
    expect(segmentNear({ x: link.x1, y: link.y1 }, { x: link.x2, y: link.y2 }, place([link]), 9)).toBe(false);
  });

  it('une bulle qui n’a de place que loin n’est montrée que si elle compte', () => {
    const box = { x: 400, y: 200, halfWidth: 60, halfHeight: 26 }; // couvre les deux côtés du trait, tout près
    const far = { id: 'a', at: { x: 400, y: 200 }, heading };
    const place = (mark: typeof far & { close?: boolean }) => placeBubbles([mark], { line, boxes: [box], size, radius: 9, clear: 6 });
    expect(place(far)).toHaveLength(1);
    expect(place({ ...far, close: true })).toEqual([]);
  });

  it('sans place, la bulle n’est pas montrée', () => {
    expect(placeBubbles([{ id: 'a', at: { x: 5, y: 5 }, heading }], { line: [], boxes: [], size: { width: 12, height: 12 }, radius: 9, clear: 6 })).toEqual([]);
  });

  it('l’aide se pose là où elle cache le moins la trajectoire, sans sortir de la carte', () => {
    const tip = { width: 190, height: 60 };
    const below = Array.from({ length: 30 }, (_, i) => ({ x: 400 + i * 5, y: 200 + i * 4 })); // la piste part en bas à droite
    expect(placeTip({ x: 400, y: 200 }, below, size, tip, 16)).not.toEqual({ left: 416, top: 216 });
    expect(placeTip({ x: 790, y: 390 }, [{ x: 0, y: 0 }], size, tip, 16)).toEqual({ right: 26, bottom: 26 });
  });

  it('tient dans la largeur d’un téléphone, où aucun côté n’a la place', () => {
    const [phone, tip] = [{ width: 324, height: 320 }, { width: 300, height: 80 }];
    expect(placeTip({ x: 150, y: 100 }, [{ x: 0, y: 0 }], phone, tip, 16)).toEqual({ left: 24, top: 116 });
    expect(placeTip({ x: 200, y: 300 }, [{ x: 0, y: 0 }], phone, tip, 16)).toEqual({ right: 24, bottom: 36 });
  });
});
