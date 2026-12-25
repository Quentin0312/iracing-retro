import { describe, expect, it } from 'vitest';
import type { RaceViewDoc } from '@/formats/generated';
// eslint-disable-next-line no-restricted-imports -- données de test, hors de src/
import fixture from '../../tests/visual/fixtures/race.json';
import { formatGap } from './format';
import { carProgressAt } from './race';
import { APEX_AT, beforeApex, costliest, duelPassage, duelPosition, duelVideo, shownBefore, writtenGaps, type DuelCorner } from './duel';

/** La course d'Oulton Park des tests visuels (noms inventés), face à un pilote plus rapide. */
const race = fixture as unknown as RaceViewDoc;
const corners = race.reference?.corners ?? [];
const trackM = race.reference?.track_m ?? 0;
const at = (id: string): DuelCorner => {
  const corner = corners.find((c) => c.id === id);
  if (!corner) throw new Error(id);
  return corner;
};
const driving = { braking_known: true, brake_m: null, min_speed_kmh: null, exit_speed_kmh: null };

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
    expect(duelPosition(corner, 1000, 0.045)).toBeCloseTo(APEX_AT + (1 - APEX_AT) / 2);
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
