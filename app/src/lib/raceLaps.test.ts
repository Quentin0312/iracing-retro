import { describe, expect, it } from 'vitest';
import type { RaceViewDoc } from '@/formats/generated';
// eslint-disable-next-line no-restricted-imports -- la fixture vit hors de src/, avec les tests visuels qui la partagent
import raceJson from '../../tests/visual/fixtures/race.json?raw';
import { stackDots, valuesFit } from '@/components/LapSpread';
import { cornerTone, exclusionReason, steadyLaps, winnerComparison } from './raceLaps';

// La vraie course d'Oulton Park, telle que le serveur la sert (fixture des tests visuels).
const race = JSON.parse(raceJson) as RaceViewDoc;

describe('mes tours sur cette course', () => {
  it('ne garde pour la régularité que les tours propres', () => {
    // Le tour 4 a une sortie notée par iRacing (invisible dans le replay) ; l'attaque probable du tour 2
    // ne retire plus le « propre ».
    expect(steadyLaps(race.laps).map((lap) => lap.n)).toEqual([2, 3, 6]);
    const why = race.laps.map((lap) => exclusionReason(lap, race.moments));
    expect(why).toEqual(['départ', null, null, 'sortie de piste', 'incident', null]);   // tour 5 : la perte de contrôle l'emporte, comme sur la frise
  });

  it('dit la sortie de piste avant un virage raté dans le même tour', () => {
    const lap = race.laps.find(({ n }) => n === 4);
    const any = race.moments[0];
    if (!lap || !any) throw new Error('fixture sans tour 4');
    const missed = { ...any, id: 'e99', kind: 'mistake', lap: 4, part_of: null };
    expect(exclusionReason(lap, [missed])).toBe('sortie de piste');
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
  const mine = (n: number) => comparison.me.find((p) => p.x === n);

  it('ne montre pas le départ', () => {
    expect(comparison.me.map((p) => p.x)).toEqual([2, 3, 4, 5, 6]);
    expect(comparison.winner?.[0]?.x).toBe(2);
  });

  it('écrit à chaque tour mon écart à celui du vainqueur', () => {
    expect(comparison.me.map((p) => p.label?.value)).toEqual(['+0,3', '−0,1', '+2,3', '+9,9', '+1,6']);
    expect(mine(2)?.label).toMatchObject({ fullValue: '+0,27\u00a0s', tone: 'loss' });
    expect(mine(3)?.label).toMatchObject({ fullValue: '−0,15\u00a0s', tone: 'gain' });
  });

  it('porte un seul signe par tour, celui que le serveur juge : l’attaque ou la défense, sinon la pression, en creux', () => {
    expect(comparison.me.map((p) => p.label?.sign)).toEqual([
      { shape: 'attack' }, // tour 2 : une attaque probable, plutôt que la pression
      { shape: 'attack', hollow: true }, // tour 3 : la pression seule
      undefined, // tour 4 : une place gagnée en évitant un incident, dite au survol
      undefined, // tour 5 : les pilotes qui me passent pendant ma perte de contrôle
      undefined, // à l'air libre
    ]);
    expect(mine(2)?.details).toEqual(['Attaque probable à Old Hall, +0,17\u00a0s', 'Je mets la pression 100\u00a0% du tour']);
    expect(mine(4)?.details?.at(-1)).toBe('J’évite l’incident de Gonçalo Ferreira Costa, P3 à P2');
  });

  it('donne au vainqueur les mêmes signes', () => {
    expect(comparison.winner?.map((p) => p.label?.sign)).toEqual([
      { shape: 'defense', hollow: true },
      { shape: 'defense' }, // tour 3 : il perd la tête
      { shape: 'attack' }, // tour 4 : il la reprend
      undefined,
      undefined,
      undefined,
    ]);
    expect(comparison.winner?.[0]?.details).toEqual(['P2 à P1', 'Sous pression 100\u00a0% du tour']);
    expect(comparison.winner?.find((p) => p.x === 4)).toMatchObject({ tone: 'loss', note: 'pas propre' });
  });

  it('met en légende la pression, avec les seuls signes creux présents', () => {
    expect(comparison.pressure).toEqual([
      { shape: 'attack', hollow: true },
      { shape: 'defense', hollow: true },
    ]);
  });

  it('nomme l’erreur, avec les places qu’elle coûte', () => {
    // Perte de contrôle notée par iRacing : le losange la montre, la raison du tour pas propre ne la répète pas.
    expect(mine(5)).toMatchObject({ tone: 'incident', note: 'pas propre', label: { text: 'incident' } });
    expect(mine(5)?.details?.[0]).toBe('Incident, je perds 5 places');
  });

  // Les tours de la 4e course au Red Bull Ring du 22/12 : le stand au tour 4, un tour pas propre plus rapide que mon meilleur.
  const lapLike = (n: number, time_s: number, more: object = {}) =>
    ({ ...race.laps[1], n, time_s, clean: true, best: false, pit: false, off_track: false, contested: [], places: 0, pressing: false, pressed: false, stance: null, start_s: null, end_s: null, ...more }) as RaceViewDoc['laps'][number];
  const winnerLike = (times: readonly number[], more: (n: number) => object = () => ({})) =>
    ({ ...race.winner, laps: times.map((time_s, i) => ({ ...race.winner?.laps[4], n: i + 2, time_s, clean: true, ...more(i + 2) })) }) as RaceViewDoc['winner'];
  const compare = (laps: RaceViewDoc['laps'], winner: RaceViewDoc['winner']) => winnerComparison({ ...race, moments: [], laps, winner });
  const offScale = ({ me, winner }: ReturnType<typeof compare>) => [me, winner ?? []].map((points) => points.filter((p) => p.offScale).map((p) => p.x));
  const pitLaps = [
    lapLike(2, 110.345),
    lapLike(3, 116.671, { clean: false, pit: true }),
    lapLike(4, 231.195, { clean: false, pit: true }),
    lapLike(5, 108.349, { best: true }),
    lapLike(6, 108.346, { clean: false, off_track: true }),
    lapLike(7, 107.59, { clean: false }),
    lapLike(8, 108.792),
    lapLike(9, 108.423),
  ];
  const steadyWinner = winnerLike([107.8, 108, 108.1, 107.7, 109.8, 108.5, 108.5, 108.7]);

  it('dit au survol la place gagnée ou perdue sur le tour quand aucun moment ne la dit, puis les virages disputés, le plus coûteux d’abord', () => {
    const contested = [
      { corner: 'V1', cost_s: 0.2, close_car: 'ahead' },
      { corner: 'V2', cost_s: 0.3, close_car: 'behind' },
    ];
    const { me } = compare([lapLike(2, 109, { contested, places: -1, position: 6 })], steadyWinner);
    expect(me[0]?.details).toEqual(['P5 à P6', 'Défense probable à Cascades, +0,30\u00a0s', 'Attaque probable à Old Hall, +0,20\u00a0s']);
  });

  it('garde l’échelle des tours normaux, le tour au stand posé au-dessus et nommé une fois', () => {
    const { me, winner } = compare(pitLaps, steadyWinner);
    expect(offScale({ me, winner, pressure: [] })).toEqual([[3, 4], []]);
    expect(me.filter((p) => p.note === 'arrêt au stand').map((p) => [p.x, p.label?.text, p.tone])).toEqual([
      [3, undefined, undefined],
      [4, 'arrêt au stand', undefined],
    ]);
  });

  it('nomme aussi l’arrêt au stand du vainqueur : mon avance sur ce tour vient de là', () => {
    const both = compare(pitLaps.filter((lap) => !lap.pit), winnerLike([107.8, 108, 108.1, 107.7, 229.8, 115, 108.5, 108.7], (n) => ([6, 7].includes(n) ? { clean: false, pit: true } : {})));
    expect(offScale(both)).toEqual([[], [6, 7]]);
    expect(both.winner?.filter((p) => p.label?.text).map((p) => [p.x, p.label?.text, p.tone])).toEqual([[6, 'arrêt au stand', undefined]]);
  });

  it('garde à l’échelle un tour lent qui reste près des autres, chez l’un comme chez l’autre', () => {
    const both = compare([108, 114, 111, 112, 113.5].map((time_s, i) => lapLike(i + 2, time_s)), winnerLike([109, 109.1, 113, 109, 109.2]));
    expect(offScale(both)).toEqual([[], []]);
  });

  it('la pluie ralentit les deux pilotes : l’échelle suit, seul un tour raté reste au-dessus', () => {
    // Cinq tours à sec, trois sous la pluie ; je finis un tour plus tôt que lui, et je rate le tour 8.
    const his = [100, 100.1, 99.9, 100, 100.2, 112, 112.3, 112.1];
    const mine = his.slice(0, -1).map((time_s, i) => lapLike(i + 2, i === 6 ? 131 : time_s + 0.8));
    expect(offScale(compare(mine, winnerLike(his)))).toEqual([[8], []]);
  });

  it('les deux au stand au même tour : au-dessus de l’échelle tous les deux', () => {
    const stop = (n: number) => (n === 4 ? { clean: false, pit: true } : {});
    const mine = [109, 109.2, 231, 109.1].map((time_s, i) => lapLike(i + 2, time_s, stop(i + 2)));
    expect(offScale(compare(mine, winnerLike([108, 108.1, 200, 108.2], stop)))).toEqual([[4], [4]]);
  });

  it('juge l’échelle sur l’écart au vainqueur : deux tours, dont un raté, se lisent quand même', () => {
    expect(offScale(compare([lapLike(2, 110.9), lapLike(3, 200)], winnerLike([108.4, 108.3])))).toEqual([[3], []]);
  });

  it('marque un tour pas propre, même plus rapide que mon meilleur tour, avec sa raison', () => {
    expect(compare(pitLaps, steadyWinner).me.filter((p) => p.tone === 'loss').map((p) => [p.x, p.note])).toEqual([
      [6, 'pas propre : sortie de piste'],
      [7, 'pas propre : incident'],
    ]);
  });
});
