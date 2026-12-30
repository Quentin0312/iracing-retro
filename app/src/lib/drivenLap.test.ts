import { describe, expect, it } from 'vitest';
import { inventedDriving } from '@/catalogue/driving';
import { trackPoints } from '@/catalogue/data';
import { clipAround, cornerNear, cornerSpans, elapsed, gapOver, gearsWithin, headingAt, lapPath, nearestOn, nodesOf, onLap, placeAt, shifts, spanAt, stretches, valueAt, whenAt, whereAt, within } from './drivenLap';

/** Un tour carré de 402 m, un point tous les 4 m : 100 m vers l'est, puis le nord, l'ouest et le sud ; le dernier pas n'en fait que 2. */
const LENGTH = 402;
const square = (() => {
  const at = (m: number): [number, number] => (m < 100 ? [m, 0] : m < 200 ? [100, m - 100] : m < 300 ? [300 - m, 100] : [0, Math.max(400 - m, 0)]);
  const places = Array.from({ length: 101 }, (_, i) => at(i * 4));
  return { x_m: places.map(([x]) => x), y_m: places.map(([, y]) => y) };
})();
const path = lapPath(square, { step_m: 4, length_m: LENGTH });

describe('un tour lu à un avancement', () => {
  it('rend la place entre deux valeurs, le nord en haut de l’écran', () => {
    expect(placeAt(path, 50)).toEqual({ x: 50, y: 0 });
    expect(placeAt(path, 150)).toEqual({ x: 100, y: -50 });
  });

  it('boucle : la fin du tour rejoint son début', () => {
    expect(placeAt(path, 401)).toEqual(placeAt(path, -1));
    expect(onLap(-10, LENGTH)).toBe(392);
    expect(valueAt([1, 2, 3], { step: 4, length: 10 }, 9)).toBeCloseTo(2); // à mi-chemin entre 3 et la première valeur
  });

  it('ne relie pas les deux bouts d’un tour fini de l’autre côté de la piste', () => {
    const apart = lapPath({ x_m: square.x_m.map((x, i) => x + (i > 60 ? 6 : 0)), y_m: square.y_m }, { step_m: 4, length_m: LENGTH }); // 6 m à droite à la fin
    expect([path.closed, apart.closed]).toEqual([true, false]);
    const parts = nodesOf(apart, 380, 420);
    expect(parts).toHaveLength(2);
    expect(parts[0]?.every(({ x }) => x === 6) && parts[1]?.[0]).toMatchObject({ x: 0, heading: { x: 1 } });
    expect(parts[0]?.at(-1)?.heading.y).toBeCloseTo(1); // il descend jusqu'au bout, sans se tourner vers le début
    expect(nodesOf(apart, 0, LENGTH)[0]?.at(-1)?.x).toBe(6);
    expect(nodesOf(path, 380, 420)).toHaveLength(1);
  });

  it('s’arrête à la ligne, même avec une valeur de trop', () => {
    const [x_m, y_m] = [[...square.x_m, 50], [...square.y_m, 50]];
    const longer = lapPath({ x_m, y_m }, { step_m: 4, length_m: LENGTH });
    expect(longer.points).toHaveLength(square.x_m.length);
    expect(nodesOf({ ...longer, closed: false }, 380, 420)).toHaveLength(2);
  });

  it('dit ne pas savoir plutôt que d’inventer', () => {
    const holed = { ...path, points: path.points.map((p, i) => (i === 10 ? null : p)) };
    expect(placeAt(holed, 38)).toBeNull();
    expect(placeAt(holed, 46)).not.toBeNull();
    expect(valueAt([1, null, 3], { step: 4, length: 12 }, 2)).toBeNull();
    expect(valueAt(null, path, 2)).toBeNull();
    // le trait s'arrête au trou et reprend après
    const parts = nodesOf(holed, 20, 60);
    expect(parts).toHaveLength(2);
    expect(parts[0]?.at(-1)?.x).toBeLessThan(40);
    expect(parts[1]?.[0]?.x).toBeGreaterThan(40);
  });

  const lap = { t_s: path.points.map((_, i) => i * 0.1), time_s: 10.05 }; // 40 m/s : les 2 derniers mètres en 0,05 s

  it('compte le temps entre deux endroits, ligne de départ comprise', () => {
    expect(elapsed(lap, path, 0, LENGTH)).toBeCloseTo(10.05);
    expect(elapsed(lap, path, 100, 300)).toBeCloseTo(5);
    expect(elapsed(lap, path, 390, LENGTH + 10)).toBeCloseTo(0.55);
    expect(elapsed(lap, path, -12, 10)).toBeCloseTo(0.55);
    expect(elapsed({ t_s: null, time_s: 10 }, path, 0, 100)).toBeNull();
  });

  it('mon écart sur un tronçon : positif quand je suis plus lent, même par-dessus la ligne', () => {
    const slower = { t_s: lap.t_s.map((t) => t * 1.1), time_s: lap.time_s * 1.1 };
    expect(gapOver(slower, lap, path, [0, 1])).toBeCloseTo(lap.time_s * 0.1);
    expect(gapOver(lap, slower, path, [100 / LENGTH, 300 / LENGTH])).toBeCloseTo(-0.5);
    expect(gapOver(slower, lap, path, [390 / LENGTH, 1 + 10 / LENGTH])).toBeCloseTo(0.055);
    expect(gapOver(lap, { t_s: null, time_s: 10 }, path, [0, 1])).toBeNull();
  });

  it('va dans le sens de la course', () => {
    expect(headingAt(path, 50)).toEqual({ x: 1, y: 0 });
    expect(headingAt(path, 150)?.y).toBeCloseTo(-1); // vers le nord, donc vers le haut
    expect([headingAt(path, 0), headingAt(path, LENGTH)]).toEqual([{ x: 1, y: 0 }, { x: 1, y: 0 }]); // sur la ligne, la fin du tour ne la fait pas tourner
    expect(headingAt(path, LENGTH - 1)?.y).toBeCloseTo(1);
  });

  it('retrouve l’endroit du tour sous la souris', () => {
    const found = nearestOn(path, { x: 103, y: -51 });
    expect(found?.m).toBeCloseTo(151);
    expect(found?.away).toBeCloseTo(3);
  });
});

describe('les tronçons d’un tour', () => {
  const phases = [
    { kind: 'throttle' as const, from_m: 0, to_m: 100 },
    { kind: 'braking' as const, from_m: 100, to_m: 130 },
    { kind: null, from_m: 130, to_m: LENGTH },
  ];

  it('se coupent aux bords de ce qu’on montre, ligne de départ comprise', () => {
    expect(within(phases, -20, 110, LENGTH)).toEqual([
      { kind: null, from_m: -20, to_m: 0 },
      { kind: 'throttle', from_m: 0, to_m: 100 },
      { kind: 'braking', from_m: 100, to_m: 110 },
    ]);
    expect(spanAt(phases, 100)?.kind).toBe('braking');
  });

  it('un rapport tenu en passant la ligne ne se lit qu’une fois', () => {
    const gears = [{ gear: 5, from_m: 0, to_m: 80 }, { gear: 3, from_m: 80, to_m: 300 }, { gear: 5, from_m: 300, to_m: LENGTH }];
    expect(gearsWithin({ gears }, -40, 120, LENGTH)).toEqual([{ gear: 5, from_m: -40, to_m: 80 }, { gear: 3, from_m: 80, to_m: 120 }]);
    expect(gearsWithin({ gears }, 100, 350, LENGTH).map(({ gear }) => gear)).toEqual([3, 5]);
  });

  it('un rapport engagé juste après la ligne, puis juste avant en fin de tour, ne se marque qu’une fois', () => {
    const engaged = (at: number) =>
      shifts({ gears: [{ gear: 3, from_m: 0, to_m: at }, { gear: 4, from_m: at, to_m: 200 }, { gear: 3, from_m: 200, to_m: 379 }, { gear: 4, from_m: 379, to_m: LENGTH }] }, LENGTH).map(({ from_m }) => from_m);
    expect(engaged(22)).toEqual([200, 379]);
    expect(engaged(120)).toEqual([120, 200, 379]);
  });

  it('portent la pédale de leur phase, et se taisent là où on ne sait pas', () => {
    const count = path.points.length;
    const lap = { phases, throttle: Array.from({ length: count }, () => 1), brake: Array.from({ length: count }, () => 0.5) };
    const shown = stretches(lap, 90, 140, path);
    expect(shown.map(({ kind, pressures }) => [kind, pressures[0]?.m, pressures.at(-1)?.m, pressures[0]?.pressure])).toEqual([
      ['throttle', 90, 100, 1],
      ['braking', 100, 130, 0.5],
    ]);
  });
});

describe('ce qu’on montre d’un virage', () => {
  const corners = [
    { apex: 0.12, kmh: 110 },
    { apex: 0.45, kmh: 80 },
    { apex: 0.995, kmh: 95 },
  ];
  const driving = inventedDriving(trackPoints, corners, 5000);
  const [lap] = driving.laps;
  const turns = corners.map(({ apex }, i) => ({ id: `V${i + 1}`, apex: apex * driving.length_m }));
  const spans = cornerSpans(lap, turns, lapPath(lap, driving));

  it('va du premier geste au plein gaz retrouvé', () => {
    const [from = 0, to = 0] = spans.get('V2') ?? [];
    const braking = lap.phases.find(({ kind, from_m }) => kind === 'braking' && from_m > 1000);
    expect(braking?.from_m).toBeGreaterThan(from);
    expect((braking?.from_m ?? 0) - from).toBeLessThan(60);
    expect(to).toBeGreaterThan(0.45 * 5000 + 100); // plein gaz 104 m après la corde
    expect(to).toBeLessThan(0.45 * 5000 + 200);
  });

  it('passe la ligne de départ sans se couper', () => {
    const [from = 0, to = 0] = spans.get('V3') ?? [];
    expect(from).toBeLessThan(4975);
    expect(to).toBeGreaterThan(5000);
  });

  it('un clic ouvre le virage qu’on y prend, sinon le plus proche', () => {
    expect(cornerNear(spans, turns, 0.45 * 5000 - 60, 5000)).toBe('V2');
    expect(cornerNear(spans, turns, 40, 5000)).toBe('V3'); // la sortie du dernier, juste après la ligne
    expect(cornerNear(spans, turns, 1100, 5000)).toBe('V1'); // en ligne droite
  });
});

describe('un tour et son film', () => {
  const line = { step: 10, length: 45 };
  const lap = { t_s: [0, 1, null, 4, 6], time_s: 7, start_s: 100 };

  it('dit quand la voiture passe à un endroit, même entre deux passages connus', () => {
    expect([0, 5, 10, 20, 30, 45].map((m) => whenAt(lap, line, m))).toEqual([100, 100.5, 101, 102.5, 104, 107]);
  });

  it('dit où elle est à un instant ; avant et après le tour, sur la ligne', () => {
    expect([99, 100, 102.5, 106, 106.5, 107, 120].map((t) => whereAt(lap, line, t))).toEqual([0, 0, 20, 40, 42.5, 45, 45]);
    for (const m of [0, 3, 17, 33, 44]) expect(whereAt(lap, line, whenAt(lap, line, m))).toBeCloseTo(m);
  });

  it('sans aucun temps connu, avance à allure égale', () => {
    expect(whereAt({ t_s: null, time_s: 10, start_s: 0 }, line, 5)).toBe(22.5);
  });

  it('montre le virage cliqué, coupé à la ligne de départ', () => {
    expect(clipAround([1000, 1400], 1200, 4000)).toEqual([1000, 1400]);
    expect(clipAround([-150, 300], 100, 4000)).toEqual([0, 300]); // le début du tour
    expect(clipAround([-150, 300], 3900, 4000)).toEqual([3800, 4000]); // la fin du précédent : assez pour y voir quelque chose
    expect(clipAround([3700, 4100], 50, 4000)).toEqual([0, 200]);
  });
});
