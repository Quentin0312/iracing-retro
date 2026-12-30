import { describe, expect, it } from 'vitest';
import { collisions, labelWidth, MARK_SPACING, MAX_DRIFT, placeLabels, spreadMarks, type LabelLayoutInput } from './labelLayout';

describe('repères écartés', () => {
  it('écarte des repères tombés au même endroit, sans que leurs cibles se chevauchent', () => {
    const marks = Array.from({ length: 7 }, (_, i) => ({ id: `m${i}`, x: 100 + (i % 2), y: 100 }));
    const spread = spreadMarks(marks);
    for (let i = 0; i < spread.length; i++)
      for (let j = i + 1; j < spread.length; j++) {
        const a = spread[i];
        const b = spread[j];
        if (a && b) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThanOrEqual(MARK_SPACING - 1);
      }
    // Le groupe reste à son endroit.
    for (const m of spread) expect(Math.hypot(m.x - 100, m.y - 100)).toBeLessThanOrEqual(MAX_DRIFT + 1.01);
    expect(spread.map((m) => m.id)).toEqual(marks.map((m) => m.id));
  });

  it('ne bouge pas des repères déjà bien séparés', () => {
    const marks = [
      { x: 0, y: 0 },
      { x: 40, y: 0 },
    ];
    expect(spreadMarks(marks)).toMatchObject(marks);
  });

  it('garde 70 repères près de leur vrai point sur un petit tracé, chacun sur sa portion de piste', () => {
    // 730 px de piste : deux lignes droites à 24 px l'une de l'autre, 28 repères groupés sur chacune, 14 ailleurs.
    const track = [{ x: 0, y: 0 }, { x: 341, y: 0 }, { x: 341, y: 24 }, { x: 0, y: 24 }];
    const marks = Array.from({ length: 70 }, (_, i) => ({ x: i < 56 ? 100 + ((i * 37) % 120) : (i - 56) * 24, y: i % 2 ? 24 : 0 }));
    const spread = spreadMarks(marks, { track, trackHalfWidth: 5 });
    spread.forEach((m, i) => {
      const home = marks[i] ?? m;
      expect(Math.hypot(m.x - home.x, m.y - home.y)).toBeLessThanOrEqual(MAX_DRIFT + 0.01);
      expect(Math.abs(m.y - home.y)).toBeLessThan(12); // plus près de sa ligne droite que de l'autre
    });
    // Serrés, mais jamais l'un sur l'autre.
    spread.forEach((a, i) => spread.slice(i + 1).forEach((b) => expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(4)));
  });
});

describe('libellés des virages', () => {
  // Une piste en ovale et deux virages serrés l'un contre l'autre, avec des repères tout autour.
  const track = Array.from({ length: 120 }, (_, i) => {
    const a = (i / 120) * 2 * Math.PI;
    return { x: 300 + 200 * Math.cos(a), y: 200 + 100 * Math.sin(a) };
  });
  const input: LabelLayoutInput = {
    track,
    trackHalfWidth: 7,
    obstacles: spreadMarks([
      { x: 500, y: 200 },
      { x: 500, y: 205 },
      { x: 498, y: 195 },
      { x: 300, y: 300 },
    ]).map((m) => ({ ...m, r: 8 })),
    labels: [
      { id: 'V1', anchor: { x: 500, y: 200 }, outside: { x: 1, y: 0 }, width: labelWidth('+0,07 s') },
      { id: 'V2', anchor: { x: 497, y: 220 }, outside: { x: 1, y: 0 }, width: labelWidth('0,00 s') },
      { id: 'V3', anchor: { x: 300, y: 300 }, outside: { x: 0, y: 1 }, width: labelWidth('−0,31 s') },
    ],
    bounds: { minX: 0, minY: 0, maxX: 700, maxY: 420 },
  };

  it('pose chaque libellé sans toucher la piste, un repère ni un autre libellé', () => {
    const placed = placeLabels(input);
    expect(placed.map((p) => p.id)).toEqual(['V1', 'V2', 'V3']);
    expect(collisions(input, placed)).toEqual([]);
  });

  it('garde le libellé près de son virage, à l’extérieur', () => {
    const v3 = placeLabels(input).find((p) => p.id === 'V3');
    expect(v3?.y).toBeGreaterThan(300);
    expect(Math.hypot((v3?.x ?? 0) - 300, (v3?.y ?? 0) - 300)).toBeLessThan(60);
  });
});

describe('trait d’un libellé', () => {
  it('ne passe pas par-dessus un autre bout de piste, même si l’extérieur du virage est de ce côté', () => {
    // Deux bouts de piste parallèles, en x = 200 et x = 230 : le virage est sur le second, son extérieur vers le premier.
    const [label] = placeLabels({
      track: [{ x: 200, y: 0 }, { x: 200, y: 400 }, { x: 230, y: 400 }, { x: 230, y: 0 }],
      trackHalfWidth: 6,
      // À droite, un repère près du trait : c'est encore mieux que d'enjamber l'autre bout de piste.
      obstacles: Array.from({ length: 21 }, (_, i) => ({ x: 245, y: 100 + 10 * i, r: 5 })),
      bounds: { minX: 0, minY: -50, maxX: 500, maxY: 450 },
      labels: [{ id: 'V2', anchor: { x: 230, y: 200 }, outside: { x: -1, y: 0 }, width: labelWidth('0,00 s') }],
    });
    expect(label?.x).toBeGreaterThan(230);
    expect(label?.cutsTrack).toBe(false);
  });

  it('ne passe pas sur le nom du virage d’à côté, quand il y a une autre place', () => {
    const input: LabelLayoutInput = {
      track: [{ x: 60, y: 60 }, { x: 170, y: 60 }, { x: 170, y: 110 }, { x: 60, y: 110 }],
      trackHalfWidth: 5,
      obstacles: [],
      labels: [
        { id: 'large', anchor: { x: 137, y: 110 }, width: 120, height: 18 },
        { id: 'étroit', anchor: { x: 126, y: 110 }, width: 80, height: 18 },
      ],
      bounds: { minX: 0, minY: 0, maxX: 230, maxY: 170 },
    };
    expect(collisions(input, placeLabels(input))).toEqual([]);
  });
});
