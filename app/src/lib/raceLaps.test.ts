import { describe, expect, it } from 'vitest';
import type { RaceViewDoc } from '@/formats/generated';
// eslint-disable-next-line no-restricted-imports -- la fixture vit hors de src/, avec les tests visuels qui la partagent
import raceJson from '../../tests/visual/fixtures/race.json?raw';
import { stackDots, valuesFit } from '@/components/LapSpread';
import { contextBand, cornerTone, exclusionReason, steadyLaps, theoreticalLap, winnerComparison } from './raceLaps';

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

  it('réunit mes meilleurs secteurs, sauf s’ils viennent tous du même tour', () => {
    expect(theoreticalLap(race.laps)).toBeCloseTo(31.343 + 39.972 + 33.356, 3);
    const all = race.laps.map((lap) => ({ ...lap, best_sectors: lap.best_sectors.map(() => lap.n === 3) }));
    expect(theoreticalLap(all)).toBeNull();
    expect(theoreticalLap([])).toBeNull();
  });

  it('colore un virage selon son écart, gris en dessous de 0,15 s', () => {
    expect(cornerTone(0.6)).toBe('loss');
    expect(cornerTone(-0.37)).toBe('gain');
    expect(cornerTone(0.144)).toBe('neutral');
    expect(cornerTone(0.145)).toBe('loss'); // écrit « +0,15 s » : même couleur que tout « +0,15 s »
    expect(cornerTone(null)).toBe('neutral');
  });

  it('empile les tours trop proches', () => {
    expect(stackDots([0, 5, 30, 32, 34], 12)).toEqual([0, 1, 0, 1, 2]);
  });

  it('écrit les temps sous les points quand ils tiennent, sinon garde les graduations', () => {
    expect(valuesFit([40, 200, 320], ['1:44.926', '1:45.203', '1:45.300'])).toBe(true);
    expect(valuesFit([40, 60], ['1:44.926', '1:44.990'])).toBe(false);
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

  it('n’écrit pas de coût quand le tour vaut ma moyenne ou mieux', () => {
    const fast = { ...race, laps: race.laps.map((lap) => (lap.n === 5 ? { ...lap, time_s: 100 } : lap)) };
    const mark = winnerComparison(fast).marks.find((m) => m.x === 5 && m.shape === 'diamond');
    expect(mark?.label).toBe('incident');
    expect(mark?.detail).toBeUndefined();
    expect(mark?.description).not.toContain('moyenne');
  });

  // Les tours de la 4e course au Red Bull Ring du 22/12 : le stand au tour 4, un tour pas propre plus rapide que mon meilleur.
  const lapLike = (n: number, time_s: number, more: object = {}) =>
    ({ ...race.laps[1], n, time_s, clean: true, best: false, pit: false, off_track: false, contested: [], start_s: null, end_s: null, ...more }) as RaceViewDoc['laps'][number];
  const pitRace = {
    ...race,
    moments: [],
    laps: [
      lapLike(2, 110.345),
      lapLike(3, 116.671, { clean: false, pit: true }),
      lapLike(4, 231.195, { clean: false, pit: true }),
      lapLike(5, 108.349, { best: true }),
      lapLike(6, 108.346, { clean: false, off_track: true }),
      lapLike(7, 107.59, { clean: false }),
      lapLike(8, 108.792),
      lapLike(9, 108.423),
    ],
  };

  it('garde l’échelle des tours normaux, le tour au stand posé au-dessus', () => {
    const { points } = winnerComparison(pitRace).me;
    expect(points.filter((p) => p.offScale).map((p) => [p.x, p.note])).toEqual([
      [3, 'arrêt au stand'],
      [4, 'arrêt au stand'],
    ]);
  });

  it('garde à l’échelle un tour lent du vainqueur qui tient sous les miens', () => {
    const winner = { ...race.winner, laps: [109, 109.1, 113, 109, 109.2].map((time_s, i) => ({ ...race.winner?.laps[0], n: i + 2, time_s })) };
    const mine = [108, 114, 111, 112, 113.5].map((time_s, i) => lapLike(i + 2, time_s));
    const both = winnerComparison({ ...pitRace, laps: mine, winner } as Parameters<typeof winnerComparison>[0]);
    expect([...both.me.points, ...(both.winner?.points ?? [])].filter((p) => p.offScale)).toEqual([]);
  });

  it('marque un tour pas propre, même plus rapide que mon meilleur tour, avec sa raison', () => {
    const { points } = winnerComparison(pitRace).me;
    expect(points.filter((p) => p.tone === 'loss').map((p) => [p.x, p.note])).toEqual([
      [6, 'pas propre : sortie de piste'],
      [7, 'pas propre : incident noté par iRacing'],
    ]);
    // Le losange d'une erreur le dit déjà : pas de deuxième signe, le survol garde la raison.
    expect(comparison.me.points.find((p) => p.x === 5)).toMatchObject({ note: 'pas propre : incident' });
    expect(comparison.me.points.find((p) => p.x === 5)?.tone).toBeUndefined();
  });
});
