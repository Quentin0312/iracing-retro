import { describe, expect, it } from 'vitest';
import type { RaceViewDoc } from '@/formats/generated';
// eslint-disable-next-line no-restricted-imports -- données de test, hors de src/
import fixture from '../../tests/visual/fixtures/race.json';
import { formatGap } from './format';
import { carProgressAt } from './race';
import { APEX_AT, beforeApex, costliest, duelPassage, duelPosition, duelVideo, phasesOf, PLOT_END, shownBefore, speedLines, writtenGaps, type DuelCorner } from './duel';

/** La course d'Oulton Park des tests visuels (noms inventés), face à un pilote plus rapide. */
const race = fixture as unknown as RaceViewDoc;
const corners = race.reference?.corners ?? [];
const trackM = race.reference?.track_m ?? 0;
const at = (id: string): DuelCorner => {
  const corner = corners.find((c) => c.id === id);
  if (!corner) throw new Error(id);
  return corner;
};
const driving = { braking_known: true, brake_m: null, min_speed_kmh: null, exit_speed_kmh: null, phases: null };

describe('la ligne d’un virage', () => {
  it('pose les deux freinages avant le point le plus lent, le plus tôt à gauche', () => {
    const corner = at('V3');
    const before = shownBefore(corner, trackM);
    const mine = beforeApex(corner.me.brake_m ?? 0, before);
    const theirs = beforeApex(corner.ref.brake_m ?? 0, before);
    expect(mine).toBeGreaterThan(0);
    expect(mine).toBeLessThan(theirs); // je freine 10 m plus tôt
    expect(theirs).toBeLessThan(APEX_AT);
  });

  it('suit ma voiture du freinage à la fin, et la perd hors du virage', () => {
    const corner = at('V3');
    expect(duelPosition(corner, trackM, corner.apex_pct)).toBeCloseTo(APEX_AT);
    expect(duelPosition(corner, trackM, corner.end_pct)).toBeCloseTo(1);
    expect(duelPosition(corner, trackM, corner.end_pct + 0.05)).toBeNull();
    expect(duelPosition(corner, trackM, corner.apex_pct - (corner.me.brake_m ?? 0) / trackM)).toBeCloseTo(beforeApex(corner.me.brake_m ?? 0, shownBefore(corner, trackM)));
  });

  it('marche pour un virage à cheval sur la ligne, et sans freinage', () => {
    const corner = { start_pct: 0.95, apex_pct: 0.01, end_pct: 0.08, me: driving, ref: driving };
    expect(shownBefore(corner, 1000)).toBeCloseTo(60);
    expect(duelPosition(corner, 1000, 0.98)).toBeCloseTo(APEX_AT / 2);
    expect(duelPosition(corner, 1000, 0.022)).toBeCloseTo(APEX_AT * 1.2); // 12 m après, à la même échelle qu'avant
  });

  it('garde la même échelle jusqu’au bout du dessin, puis resserre la fin de la ligne droite', () => {
    const corner = { start_pct: 0.1, apex_pct: 0.2, end_pct: 0.6, me: { ...driving, brake_m: 100 }, ref: driving };
    const drawn = (115 * (PLOT_END - APEX_AT)) / APEX_AT;
    expect(duelPosition(corner, 1000, 0.2 + drawn / 1000)).toBeCloseTo(PLOT_END);
    expect(duelPosition(corner, 1000, 0.2 + (drawn + 400) / 2000)).toBeCloseTo((1 + PLOT_END) / 2);
    expect(duelPosition(corner, 1000, 0.6)).toBeCloseTo(1);
  });
});

describe('nos vitesses', () => {
  const corner = { ...at('V3'), start_pct: 0.1, apex_pct: 0.2, end_pct: 0.4, me: { ...driving, brake_m: 100 }, ref: { ...driving, brake_m: 80 } };
  const speed = { from_m: -120, step_m: 40, my_kmh: [180, 170, 120, 80, 100, 130, 150], ref_kmh: [180, 180, 130, 100, 110, 130, 150] };

  it('sur la même échelle, la plus haute au-dessus, sans sortir du dessin', () => {
    const lines = speedLines({ ...corner, speed }, 1000);
    expect(lines?.me.points.map((p) => p.y)).toEqual([0.1, 0.6, 1, 0.8]); // de 80 m avant à 40 m après
    expect(lines?.ref.points[2]).toEqual({ x: APEX_AT, y: 0.8 });
    expect(lines?.me.label).toEqual({ x: APEX_AT, y: 1, above: false });
    expect(lines?.ref.label).toEqual({ x: APEX_AT, y: 0.8, above: true });
  });

  it('écrivent la vitesse la plus basse de ce virage, pas celle du virage d’avant', () => {
    const chicane = { ...corner, start_pct: 0.15, speed: { ...speed, my_kmh: [60, 60, 120, 80, 100, 130, 150] } }; // 80 m avant : encore la sortie du précédent
    expect(speedLines(chicane, 1000)?.me.label.x).toBe(APEX_AT);
  });

  it('s’arrêtent à la fin du virage, et n’existent pas sans les deux', () => {
    expect(speedLines({ ...corner, end_pct: 0.21, speed }, 1000)?.me.points).toHaveLength(3);
    expect(speedLines({ ...corner, speed: null }, 1000)).toBeNull();
    expect(speedLines({ ...corner, speed: { ...speed, ref_kmh: speed.ref_kmh.map(() => null) } }, 1000)).toBeNull();
  });

  it('écrivent leur nombre à l’écart des deux courbes', () => {
    for (const c of corners) {
      const lines = speedLines(c, trackM);
      if (!lines) throw new Error(c.id);
      const all = [...lines.me.points, ...lines.ref.points];
      for (const { label } of [lines.me, lines.ref]) {
        const near = all.filter((p) => Math.abs(p.x - label.x) < 0.07);
        expect(near.every((p) => (label.above ? p.y >= label.y : p.y <= label.y))).toBe(true);
      }
      expect(lines.me.label.above).not.toBe(lines.ref.label.above);
    }
  });
});

describe('mes gestes', () => {
  const marks = { brake_m: 104, turn_in_m: 60, release_m: 40, throttle_m: 30, first_drop_m: null, full_throttle_m: -20 };
  const phases = (change: Partial<typeof marks | { first_drop_m: number; turn_in_m: null; throttle_m: null; full_throttle_m: null }>, brake: number | null = 100) =>
    phasesOf({ start_pct: 0.1, apex_pct: 0.2, end_pct: 0.4, me: { brake_m: brake, phases: { ...marks, ...change } }, ref: driving }, 1000);
  const kinds = (list: ReturnType<typeof phases>) => list.map((p) => p.kind);

  it('se suivent du freinage à la pleine charge', () => {
    const all = phases({});
    expect(kinds(all)).toEqual(['braking', 'trail', 'pickup', 'full']);
    expect(all[0]?.to).toBe(all[1]?.from);
    expect(all[1]?.to).toBeLessThan(all[2]?.from ?? 0); // aucune pédale entre les deux
    expect(all[3]?.to).toBe(PLOT_END);
  });

  it('gardent un relâchement pendant la reprise, s’il se voit', () => {
    expect(kinds(phases({ first_drop_m: 5 }))).toEqual(['braking', 'trail', 'lift', 'again', 'full']);
    expect(kinds(phases({ first_drop_m: 28 }))).toEqual(['braking', 'trail', 'pickup', 'full']);
  });

  it('ne montrent que ceux qui sont une habitude', () => {
    expect(kinds(phases({ turn_in_m: null }))).toEqual(['braking', 'pickup', 'full']);
    expect(kinds(phases({ turn_in_m: 110 }))).toEqual(['trail', 'pickup', 'full']); // je tourne déjà en freinant
    expect(kinds(phases({ throttle_m: null }))).toEqual(['braking', 'trail']);
    expect(kinds(phases({ full_throttle_m: null }))).toEqual(['braking', 'trail', 'pickup']);
  });

  it('se dessinent même quand les positions ne montrent pas mon freinage, ou trop tard', () => {
    expect(kinds(phases({}, null))).toEqual(['braking', 'trail', 'pickup', 'full']);
    expect(kinds(phases({ turn_in_m: null }, 35))).toEqual(['braking', 'pickup', 'full']);
    const corner = { start_pct: 0.1, apex_pct: 0.2, end_pct: 0.4, me: { brake_m: null, phases: marks }, ref: driving };
    expect(shownBefore(corner, 1000)).toBeCloseTo(104 * 1.15);
  });

  it('n’existent pas sans ma télémétrie', () => {
    expect(phasesOf({ ...at('V3'), me: driving }, trackM)).toEqual([]);
  });
});

describe('mon passage', () => {
  it('est pris dans mon tour de comparaison, un virage après l’autre', () => {
    const lap = race.laps.find((l) => l.n === race.reference?.my_lap);
    const passages = corners.map((c) => duelPassage(race, c));
    passages.forEach((p, i) => {
      expect(p?.from).toBeGreaterThanOrEqual(lap?.start_s ?? Infinity);
      expect(p?.to).toBeLessThanOrEqual(lap?.end_s ?? 0);
      expect(p?.apex).toBeGreaterThan(p?.from ?? Infinity);
      if (i > 0) expect((p?.from ?? Infinity) - (passages[i - 1]?.to ?? 0)).toBeLessThan(0.11);
    });
  });

  it('commence avant le freinage, même avant la ligne d’arrivée', () => {
    const lap = race.laps.find((l) => l.n === race.reference?.my_lap);
    const first = { ...at('V1'), start_pct: 0, apex_pct: 80 / trackM, me: { ...driving, brake_m: 120 } };
    const from = duelPassage(race, first)?.from ?? Infinity;
    expect(from).toBeLessThan(lap?.start_s ?? 0);
    expect(duelPosition(first, trackM, carProgressAt(race.timeline, String(race.me), from) ?? 0)).toBeLessThan(beforeApex(120, shownBefore(first, trackM)));
  });

  it('n’a de vidéo que si elle est sur le disque', () => {
    const range = { from: 0, to: 800, videoStart: 0 };
    const corner = at('V3');
    const video = duelVideo(race, corner, [{ src: '/media/a.mp4', ...range }]);
    expect(video?.segments).toHaveLength(1);
    expect(video?.thumbnail.at).toBeCloseTo(duelPassage(race, corner)?.apex ?? 0);
    // Le jeu s'est figé 2 s avant ce tour : la vidéo ne les a pas.
    const frozen = duelVideo(race, corner, [{ src: '/media/a.mp4', ...range, jumps: [{ from: 1, to: 3 }] }]);
    expect(frozen?.thumbnail.at).toBeCloseTo((duelPassage(race, corner)?.apex ?? 0) - 2);
    expect(duelVideo(race, corner, [{ src: null, ...range }])).toBeNull();
    // Un extrait qui s'arrête avant le point le plus lent ne montre pas le virage.
    expect(duelVideo(race, corner, [{ src: '/media/a.mp4', from: 0, to: (duelPassage(race, corner)?.apex ?? 0) - 1, videoStart: 0 }])).toBeNull();
    expect(duelVideo(race, corner, [{ src: '/media/a.mp4', from: 0, to: 50, videoStart: 0 }])).toBeNull();
  });
});

it('montre d’emblée le virage où je perds le plus', () => {
  expect(costliest(corners)?.id).toBe('V2');
  expect(costliest(corners.map((c) => ({ ...c, loss_s: null })))).toBeNull();
});

it('écrit une entrée et une sortie qui font l’écart du virage, au centième', () => {
  expect(writtenGaps({ loss_s: 0.258, entry_loss_s: 0.324, exit_loss_s: -0.066 })).toEqual({ entry: 0.33, exit: -0.07 });
  for (const c of corners) {
    const { entry, exit } = writtenGaps(c);
    expect((entry ?? 0) + (exit ?? 0)).toBeCloseTo(Math.round((c.loss_s ?? 0) * 100) / 100, 5);
    expect(Math.abs((entry ?? 0) - (c.entry_loss_s ?? 0))).toBeLessThan(0.011);
  }
  // Les demi-centièmes s'arrondissent comme sur la carte (« +0,15 s », « −0,13 s »).
  for (const [loss, entry, exit] of [[0.145, 0.1, 0.045], [-0.125, -0.1, -0.025]] as const) {
    const written = writtenGaps({ loss_s: loss, entry_loss_s: entry, exit_loss_s: exit });
    expect(formatGap((written.entry ?? 0) + (written.exit ?? 0))).toBe(formatGap(loss));
  }
  expect(writtenGaps({ loss_s: null, entry_loss_s: null, exit_loss_s: null })).toEqual({ entry: null, exit: null });
});
