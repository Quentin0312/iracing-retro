import { describe, expect, it } from 'vitest';
import {
  assignLanes,
  carProgressAt,
  formatPlaces,
  groupMarks,
  happensInLap,
  lapSpan,
  mainMistake,
  mapPointAt,
  mergeSpans,
  momentKind,
  momentLabel,
  raceStateAt,
  type RaceLap,
  type RaceMoment,
  type RaceTimeline,
} from './race';

const moment = (over: Partial<RaceMoment>): RaceMoment => ({
  id: 'e01',
  kind: 'overtake',
  tags: [],
  start_s: 100,
  end_s: 112,
  peak_s: 108,
  play_from_s: 104,
  lap: 2,
  opponent: 'Søren Holm',
  opponent_car_idx: 0,
  position_before: 3,
  position_after: 2,
  part_of: null,
  counted: true,
  my_reaction: null,
  time_lost_s: null,
  clip: 'c01',
  ...over,
});

const lap = (n: number, start: number, end: number, over: Partial<RaceLap> = {}): RaceLap => ({
  n,
  time_s: end - start,
  sectors_s: [],
  position: 3,
  places: 0,
  start_s: start,
  end_s: end,
  clean: true,
  pit: false,
  off_track: false,
  best: false,
  best_sectors: [],
  pressing_share: 0,
  pressed_share: 0,
  pressing: false,
  pressed: false,
  contested: [],
  stance: null,
  ...over,
});

describe('moments', () => {
  it('range chaque type de la détection dans une catégorie de la frise', () => {
    expect(momentKind({ kind: 'overtake' })).toBe('overtake');
    expect(momentKind({ kind: 'overtaken' })).toBe('overtaken');
    expect(momentKind({ kind: 'incident' })).toBe('mistake');
    expect(momentKind({ kind: 'off_track' })).toBe('mistake');
    expect(momentKind({ kind: 'battle' })).toBe('battle');
    expect(momentKind({ kind: 'start' })).toBe('start');
    expect(momentKind({ kind: 'avoidance' })).toBe('other');
    // Une esquive qui me fait gagner une place : un triangle vert, comme sur la carte de La semaine.
    expect(momentKind({ kind: 'avoidance', position_before: 3, position_after: 2 })).toBe('overtake');
    // Une voiture en perdition passée sans réaction : pas un dépassement comme les autres (gris).
    expect(momentKind({ kind: 'overtake', counted: false, my_reaction: 'none' })).toBe('passed');
    expect(momentKind({ kind: 'overtake', counted: false, my_reaction: 'reaction' })).toBe('overtake');
    // Réaction impossible à mesurer : dite comme une esquive, comme l'incident évité (écart N°20).
    expect(momentKind({ kind: 'overtake', counted: false, my_reaction: null })).toBe('overtake');
    // Une esquive qui me coûte une place au passage : rien de vert (P10 à P11).
    expect(momentKind({ kind: 'overtake', counted: false, my_reaction: 'reaction', position_before: 10, position_after: 11 })).toBe('other');
    expect(momentKind({ kind: 'overtake', counted: false, my_reaction: 'reaction', position_before: 8, position_after: 7 })).toBe('overtake');
    // Avec un contact, ce n'est pas une esquive (l'incident est le mien) : rien de vert.
    expect(momentKind({ kind: 'overtake', counted: false, my_reaction: 'contact' })).toBe('passed');
  });

  it('nomme chaque moment', () => {
    expect(momentLabel(moment({}))).toBe('Je dépasse Søren Holm, P3 à P2');
    expect(momentLabel(moment({ kind: 'overtaken', position_before: 2, position_after: 4 }))).toBe(
      'Søren Holm me dépasse, P2 à P4',
    );
    // Une place qui contredit l'action ne s'écrit pas.
    expect(momentLabel(moment({ position_before: 10, position_after: 12 }))).toBe('Je dépasse Søren Holm');
    expect(momentLabel(moment({ counted: false, my_reaction: 'none', position_before: 10, position_after: 11 }))).toBe('Je passe Søren Holm, en difficulté');
    expect(momentLabel(moment({ kind: 'overtaken', position_before: 4, position_after: 2 }))).toBe('Søren Holm me dépasse');
    expect(momentLabel(moment({ kind: 'battle' }))).toBe('Bataille avec Søren Holm');
    expect(momentLabel(moment({ kind: 'incident', tags: ['damage'], opponent: null }))).toBe('Incident avec dégâts');
    // Un contact qui abîme ma voiture reste un contact (écart N°19 : les dégâts sont notés en plus).
    expect(momentLabel(moment({ kind: 'incident', tags: ['probable_contact', 'damage'], opponent: 'Gonçalo' }))).toBe(
      'Contact avec Gonçalo',
    );
    expect(momentLabel(moment({ counted: false, my_reaction: null, opponent: 'Gonçalo' }))).toBe(
      'J’évite l’incident de Gonçalo, P3 à P2',
    );
    expect(momentLabel(moment({ kind: 'start', position_before: 3 }))).toBe('Départ en P3');
    expect(momentLabel(moment({ kind: 'incident', tags: ['lost_control'], opponent: null }))).toBe('Incident');
    expect(momentLabel(moment({ kind: 'avoidance', opponent: 'Gonçalo' }))).toBe('J’évite l’incident de Gonçalo, P3 à P2');
    expect(momentLabel(moment({ kind: 'avoidance', opponent: 'Andrés Ruiz Navarro' }))).toBe('J’évite l’incident d’Andrés Ruiz Navarro, P3 à P2');
    expect(momentLabel(moment({ kind: 'avoidance', opponent: 'Émilien' }))).toBe('J’évite l’incident d’Émilien, P3 à P2');
    expect(momentLabel(moment({ counted: false, my_reaction: 'none' }))).toBe('Je passe Søren Holm, en difficulté, P3 à P2');
  });

  it('dit sur quels tours se passe un moment', () => {
    const laps = [lap(1, 40, 150), lap(2, 150, 255), lap(3, 255, 360)];
    expect(lapSpan(160, 170, laps)).toBe('tour 2');
    expect(lapSpan(45, 300, laps)).toBe('tours 1 à 3');
    expect(lapSpan(30, 60, laps)).toBe('tour 1');
  });
});

describe('timeline', () => {
  const timeline: RaceTimeline = {
    start_s: 100,
    step_s: 1,
    position: [3, 3, 2],
    lap: [1, 1, 2],
    ahead: [5, 5, 0],
    gap_ahead_s: [0.4, 0.3, 1.2],
    behind: [0, 0, 5],
    gap_behind_s: [0.8, 0.9, 0.1],
    cars: { '9': [0.9, 0.99, 0.05], '5': [null, 0.5, 0.6] },
  };

  it('donne ma position et mes écarts à un instant', () => {
    expect(raceStateAt(timeline, 102.2)).toMatchObject({ position: 2, lap: 2, ahead: 0, gapAhead: 1.2 });
    expect(raceStateAt(timeline, 50)?.position).toBe(3);
  });

  it('interpole l’avancement, y compris au passage de la ligne', () => {
    expect(carProgressAt(timeline, '9', 100.5)).toBeCloseTo(0.945);
    expect(carProgressAt(timeline, '9', 101.5)).toBeCloseTo(0.02);
    expect(carProgressAt(timeline, '5', 100.2)).toBeCloseTo(0.5);
    expect(carProgressAt(timeline, '7', 100)).toBeNull();
  });

  it('place un avancement sur le tracé', () => {
    const points = [
      [0, 0, 0],
      [0.5, 100, 0],
      [0.75, 100, 100],
    ];
    expect(mapPointAt(points, 0.25)).toEqual({ x: 50, y: 0 });
    expect(mapPointAt(points, 0.875)).toEqual({ x: 50, y: 50 });
  });
});

describe('frise', () => {
  it('range les éléments qui se chevauchent sur des rangées différentes', () => {
    expect(assignLanes([{ start: 0, end: 10 }, { start: 5, end: 8 }, { start: 11, end: 20 }, { start: 9, end: 12 }])).toEqual([
      0, 1, 0, 1,
    ]);
    expect(assignLanes([{ start: 0, end: 10 }, { start: 11, end: 12 }], 4)).toEqual([0, 1]);
  });

  it('réunit les marques proches du même genre, pas celles de genres différents', () => {
    const marks = groupMarks(
      [
        { kind: 'overtaken', at: 12 },
        { kind: 'overtaken', at: 10 },
        { kind: 'overtake', at: 11 },
        { kind: 'overtaken', at: 40 },
      ],
      (t) => t,
      5,
    );
    expect(marks.map((m) => [m.kind, m.members.length])).toEqual([
      ['overtaken', 1],
      ['overtake', 1],
      ['overtaken', 1],
      ['overtaken', 1],
    ]);
    expect(groupMarks([{ kind: 'overtaken', at: 10 }, { kind: 'overtaken', at: 12 }], (t) => t, 5)[0]?.members).toHaveLength(2);
  });
});

describe('tableau des tours', () => {
  it('écrit les places gagnées et perdues avec leur signe', () => {
    expect(formatPlaces(1)).toBe('+1');
    expect(formatPlaces(-2)).toBe('\u22122');
    expect(formatPlaces(0)).toBe('');
  });

  it('nomme la faute la plus grave du tour, dans le tour qu’events.json lui donne', () => {
    const off = moment({ id: 'e10', kind: 'off_track', lap: 4, start_s: 361, peak_s: 367, opponent: null, position_before: 2, position_after: 2, time_lost_s: 0.1 });
    const contact = { ...off, id: 'e11', kind: 'incident', start_s: 400, peak_s: 406, tags: ['probable_contact'], opponent: 'Matteo Conti', position_after: 4, time_lost_s: 4.9 };
    expect(mainMistake(lap(4, 360, 465), [off, contact])?.id).toBe('e11');
    // À gravité égale, celle qui coûte le plus de temps.
    expect(mainMistake(lap(4, 360, 465), [off, { ...off, id: 'e12', time_lost_s: 2 }])?.id).toBe('e12');
    // Dans l'évitement qui l'a causée, elle explique encore le tour ; dans une autre faute, c'est celle-ci.
    const dodge = { ...off, id: 'e09', kind: 'avoidance' };
    expect(mainMistake(lap(4, 360, 465), [dodge, { ...off, part_of: 'e09' }])?.id).toBe('e10');
    expect(mainMistake(lap(4, 360, 465), [contact, { ...off, part_of: 'e11' }])?.id).toBe('e11');
    // Sa fenêtre s'ouvre avant la ligne, dans le tour d'avant : elle reste au tour 4.
    const early = { ...contact, start_s: 356, peak_s: 362 };
    expect(happensInLap(lap(3, 255, 360), early)).toBe(false);
    expect(happensInLap(lap(4, 360, 465), early)).toBe(true);
    expect(happensInLap(lap(4, 360, 465), { ...early, lap: null })).toBe(true);
  });
});

describe('mergeSpans', () => {
  it('réunit les batailles proches contre un même pilote', () => {
    const items = [
      { id: 'a', who: 'Ono', start: 0, end: 50 },
      { id: 'b', who: 'Keller', start: 20, end: 30 },
      { id: 'c', who: 'Ono', start: 55, end: 80 },
      { id: 'd', who: 'Ono', start: 200, end: 210 },
    ];
    const merged = mergeSpans(items, (i) => i.who);
    expect(merged.map((m) => [m.first.id, m.start, m.end])).toEqual([
      ['a', 0, 80],
      ['b', 20, 30],
      ['d', 200, 210],
    ]);
  });
});
