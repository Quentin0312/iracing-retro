import { describe, expect, it } from 'vitest';
import type { RaceViewDoc } from '@/formats/generated';
// eslint-disable-next-line no-restricted-imports -- la fixture vit hors de src/, avec les tests visuels qui la partagent
import raceJson from '../../tests/visual/fixtures/race.json?raw';
import { stackDots, valuesFit } from '@/components/LapSpread';
import { contextBand, cornerTone, exclusionReason, happensInLap, steadyLaps, winnerComparison, worstCorner } from './raceLaps';

// La vraie course d'Oulton Park, telle que le serveur la sert (fixture des tests visuels).
const race = JSON.parse(raceJson) as RaceViewDoc;

describe('mes tours sur cette course', () => {
  it('ne garde pour la régularité que les tours propres selon iRacing', () => {
    // Le tour 4 a une sortie notée par iRacing (invisible dans le replay) ; l'attaque probable du tour 2
    // ne retire plus le « propre ».
    expect(steadyLaps(race.laps).map((lap) => lap.n)).toEqual([2, 3, 6]);
    const why = race.laps.map((lap) => exclusionReason(lap, race.moments));
    expect(why).toEqual(['départ', null, null, 'sortie de piste', 'incident', null]);   // tour 5 : la perte de contrôle l'emporte, comme sur la frise
  });

  it('colore un virage selon son écart, gris en dessous de 0,05 s', () => {
    expect(cornerTone(0.6)).toBe('loss');
    expect(cornerTone(-0.37)).toBe('gain');
    expect(cornerTone(0.047)).toBe('neutral');
    expect(cornerTone(null)).toBe('neutral');
    expect(worstCorner(race.corners)?.id).toBe('V3');
    expect(worstCorner(race.corners.map((c) => ({ ...c, gap_s: -0.1 })))).toBeNull();
  });

  it('empile les tours trop proches', () => {
    expect(stackDots([0, 5, 30, 32, 34], 12)).toEqual([0, 1, 0, 1, 2]);
  });

  it('écrit les temps sous les points quand ils tiennent, sinon garde les graduations', () => {
    expect(valuesFit([40, 200, 320], ['1:44.926', '1:45.203', '1:45.300'])).toBe(true);
    expect(valuesFit([40, 60], ['1:44.926', '1:44.990'])).toBe(false);
  });

  it('rattache un moment au tour de son pic, pas au début de sa fenêtre', () => {
    const lap = race.laps[3];
    const next = race.laps[4];
    const first = race.moments[0];
    if (!lap || !next || !first || lap.end_s == null) throw new Error('fixture');
    const moment = { ...first, kind: 'off_track', start_s: lap.end_s - 5, peak_s: lap.end_s + 3, end_s: lap.end_s + 8 };
    expect(happensInLap(lap, moment)).toBe(false);
    expect(happensInLap(next, moment)).toBe(true);
    // Un incident commence à la perte de contrôle : son début compte.
    expect(happensInLap(lap, { ...moment, kind: 'incident' })).toBe(true);
  });
});

describe('mon chrono face au vainqueur', () => {
  const comparison = winnerComparison(race);

  it('ne montre pas le départ', () => {
    expect(comparison.me.points.map((p) => p.x)).toEqual([2, 3, 4, 5, 6]);
    expect(comparison.winner?.points[0]?.x).toBe(2);
  });

  it('porte la pression en bandes, au-dessus et au-dessous', () => {
    expect(comparison.me.bands.map((b) => [b.x, b.above, b.below])).toEqual([
      [2, true, false],
      [3, true, false],
    ]);
    expect(contextBand({ n: 2, pressing: false, pressed: true, pressing_share: 0, pressed_share: 1 }, 'winner')?.description).toBe(
      'sous pression 100\u00a0% du tour',
    );
  });

  it('nomme l’erreur avec son coût, sinon l’attaque ou la défense probable, et place les dépassements', () => {
    const byLap = (n: number) => comparison.marks.filter((m) => m.x === n);
    expect(byLap(2)[0]).toMatchObject({ shape: 'square' });
    expect(byLap(2)[0]?.description).toBe('Attaque probable à Old Hall, +0,17\u00a0s sur mon temps médian dans ce virage');
    expect(byLap(5)[0]).toMatchObject({ shape: 'diamond', tone: 'incident', label: 'incident' });   // perte de contrôle notée par iRacing
    expect(byLap(5)[0]?.description).toContain('je perds 5 places');
    expect(byLap(4).map((m) => m.shape)).toEqual(['up']);
    // Les pilotes qui me passent pendant ma sortie en sont la conséquence : pas de triangle rouge.
    expect(comparison.marks.filter((m) => m.shape === 'down')).toEqual([]);
  });
});
