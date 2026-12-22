import { describe, expect, it } from 'vitest';
import {
  adjacentMoment,
  assignLanes,
  carProgressAt,
  formatClock,
  formatPlaces,
  groupLabel,
  groupMarks,
  happensInLap,
  lapNote,
  lapSpan,
  locatePlaylist,
  mainMistake,
  mapPointAt,
  neighbourFrame,
  mergeSpans,
  steadyPositions,
  momentKind,
  momentLabel,
  playlistDuration,
  playlistPosition,
  playlistTime,
  raceStateAt,
  segmentFor,
  type RaceLap,
  type RaceMoment,
  type RaceTimeline,
  type VideoSegment,
} from './race';

const moment = (over: Partial<RaceMoment>): RaceMoment => ({
  id: 'e01',
  kind: 'overtake',
  tags: [],
  start_s: 100,
  end_s: 112,
  peak_s: 108,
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
    // Avec un contact, ce n'est pas une esquive (l'incident est le mien) : rien de vert.
    expect(momentKind({ kind: 'overtake', counted: false, my_reaction: 'contact' })).toBe('passed');
  });

  it('nomme chaque moment', () => {
    expect(momentLabel(moment({}))).toBe('Je dépasse Søren Holm, P3 à P2');
    expect(momentLabel(moment({ kind: 'overtaken', position_before: 2, position_after: 4 }))).toBe(
      'Søren Holm me dépasse, P2 à P4',
    );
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

describe('vidéo', () => {
  const segments: VideoSegment[] = [
    { src: 'a.mp4', videoStart: 38, from: 40, to: 100 },
    { src: 'b.mp4', videoStart: 370, from: 374, to: 404 },
  ];

  it('enchaîne les clips du résumé sur une seule ligne de temps', () => {
    expect(playlistDuration(segments)).toBe(90);
    expect(playlistTime(segments, 1, 384)).toBe(70);
    expect(locatePlaylist(segments, 70)).toEqual({ index: 1, t: 384 });
    expect(locatePlaylist(segments, 10)).toEqual({ index: 0, t: 50 });
  });

  it('place un instant de la course sur la ligne de temps de la vidéo, s’il y est montré', () => {
    expect(playlistPosition(segments, 50)).toBe(10);
    expect(playlistPosition(segments, 384)).toBe(70);
    expect(playlistPosition(segments, 200)).toBeNull();
  });

  it('trouve le clip qui montre un instant, sinon le suivant', () => {
    expect(segmentFor(segments, 50)).toBe(0);
    expect(segmentFor(segments, 200)).toBe(1);
    expect(segmentFor(segments, 900)).toBe(1);
    expect(segmentFor([], 10)).toBeNull();
  });

  it('écrit l’heure de la vidéo', () => {
    expect(formatClock(65.4)).toBe('1:05');
    expect(formatClock(760)).toBe('12:40');
  });
});

describe('groupes de la frise', () => {
  it('nomme un groupe de marques réunies', () => {
    expect(groupLabel('overtaken', 4)).toBe('4 pilotes me dépassent');
    expect(groupLabel('overtake', 2)).toBe('Je dépasse 2 pilotes');
  });
});

describe('tableau des tours', () => {
  it('écrit les places gagnées et perdues avec leur signe', () => {
    expect(formatPlaces(1)).toBe('+1');
    expect(formatPlaces(-2)).toBe('\u22122');
    expect(formatPlaces(0)).toBe('');
  });

  it('choisit le fait marquant de chaque tour', () => {
    const inLap3 = (over: Partial<RaceMoment>) => moment({ lap: 3, ...over });
    const moments = [moment({ start_s: 160, peak_s: 168 }), inLap3({ id: 'e02', kind: 'overtaken', start_s: 300, peak_s: 308, opponent: 'Jan' }),
      inLap3({ id: 'e03', kind: 'overtaken', start_s: 301, peak_s: 309, opponent: 'Mark' })];
    expect(lapNote(lap(2, 150, 255), moments)).toBe('Je dépasse Søren Holm');
    expect(lapNote(lap(3, 255, 360), moments)).toBe('2 pilotes me dépassent');
    // Les pilotes qui me passent pendant mon erreur en sont la conséquence (part_of, d'events.json) :
    // comptés dans ses places perdues, de la place avant à la place après.
    const spin = inLap3({ id: 'e04', kind: 'off_track', start_s: 299, end_s: 320, peak_s: 300, opponent: null, position_before: 2, position_after: 4 });
    const during = moments.map((m) => (m.id === 'e01' ? m : { ...m, part_of: 'e04' }));
    expect(lapNote(lap(3, 255, 360), [...during, spin])).toBe('Sortie de piste, je perds 2 places');
    expect(lapNote(lap(3, 255, 360), [...during, spin, inLap3({ id: 'e05', start_s: 330, peak_s: 338 })])).toBe(
      'Sortie de piste, je perds 2 places, je dépasse 1 pilote',
    );
    const slow = inLap3({ id: 'e07', kind: 'incident', start_s: 299, end_s: 302, peak_s: 300, opponent: null, position_before: 2, position_after: 2 });
    expect(lapNote(lap(3, 255, 360), [...moments, slow])).toBe('Incident, 2 pilotes me dépassent');
    const pass = inLap3({ start_s: 300, peak_s: 308 });
    const both = [pass, inLap3({ id: 'e05', kind: 'overtaken', start_s: 310, peak_s: 318, opponent: 'Mark' })];
    expect(lapNote(lap(3, 255, 360), both)).toBe('Je dépasse 1 pilote, 1 me dépasse');
    const contact = inLap3({ id: 'e06', kind: 'incident', start_s: 299, end_s: 304, peak_s: 300, opponent: 'Matteo Conti', tags: ['probable_contact'], position_before: 3, position_after: 3 });
    expect(lapNote(lap(3, 255, 360), [contact])).toBe('Contact avec Matteo Conti');
    expect(lapNote(lap(3, 255, 360), [contact, pass])).toBe('Contact, je dépasse 1 pilote');
    // L'incident évité dit la place qu'il me fait gagner ; une voiture en perdition passée sans réaction est nommée.
    const avoid = inLap3({ id: 'e08', kind: 'avoidance', start_s: 300, peak_s: 304, opponent: 'Gonçalo' });
    expect(lapNote(lap(3, 255, 360), [avoid, { ...pass, part_of: 'e08', counted: false, my_reaction: 'reaction' }])).toBe('J’évite l’incident de Gonçalo');
    expect(lapNote(lap(3, 255, 360), [{ ...avoid, position_before: null, position_after: null }])).toBe('J’évite l’incident de Gonçalo');
    expect(lapNote(lap(3, 255, 360), [inLap3({ start_s: 300, counted: false, my_reaction: 'none' })])).toBe('Je passe Søren Holm, en difficulté');
    expect(lapNote(lap(4, 360, 465, { best: true }), moments)).toBe('Meilleur tour');
    expect(lapNote(lap(1, 40, 150), [])).toBe('Départ');
    expect(lapNote(lap(1, 40, 150), [moment({ lap: 1, start_s: 60 })])).toBe('Départ, je dépasse Søren Holm');
  });

  it('nomme la faute la plus grave du tour, dans le tour qu’events.json lui donne', () => {
    const off = moment({ id: 'e10', kind: 'off_track', lap: 4, start_s: 361, peak_s: 367, opponent: null, position_before: 2, position_after: 2, time_lost_s: 0.1 });
    const contact = { ...off, id: 'e11', kind: 'incident', start_s: 400, peak_s: 406, tags: ['probable_contact'], opponent: 'Matteo Conti', position_after: 4, time_lost_s: 4.9 };
    expect(lapNote(lap(4, 360, 465), [off, contact])).toBe('Contact avec Matteo Conti, je perds 2 places');
    // À gravité égale, celle qui coûte le plus de temps.
    expect(mainMistake(lap(4, 360, 465), [off, { ...off, id: 'e12', time_lost_s: 2 }])?.id).toBe('e12');
    // Sa fenêtre s'ouvre avant la ligne, dans le tour d'avant : elle reste au tour 4.
    const early = { ...contact, start_s: 356, peak_s: 362 };
    expect(lapNote(lap(3, 255, 360), [early])).toBe('');
    expect(lapNote(lap(4, 360, 465), [early])).toContain('Contact');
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

describe('steadyPositions', () => {
  it('ignore une place tenue moins de trois secondes', () => {
    expect(steadyPositions([3, 3, 2, 3, 3, 4, 4, 4, 4, null, 5])).toEqual([3, 3, 3, 3, 3, 4, 4, 4, 4, null, 5]);
  });
});

describe('lecteur : image par image et moments voisins', () => {
  it('avance et recule d’une image à 60 i/s, sans dériver', () => {
    let t = 2;
    for (let k = 0; k < 120; k++) t = neighbourFrame(t, 1);
    expect(Math.floor(t * 60)).toBe(240);
    for (let k = 0; k < 120; k++) t = neighbourFrame(t, -1);
    expect(Math.floor(t * 60)).toBe(120);
  });

  const segments = [
    { src: 'a', videoStart: 0, from: 10, to: 30 },
    { src: 'a', videoStart: 0, from: 100, to: 130 },
  ];
  const items = [
    { id: 'c', at: 120, start: 118 },
    { id: 'hors', at: 60, start: 58 },
    { id: 'a', at: 16, start: 15 },
    { id: 'b', at: 105, start: 104 },
  ];
  const go = (position: number, direction: -1 | 1) => adjacentMoment(items, segments, position, direction)?.id ?? null;

  it('saute les moments que la vidéo ne montre pas', () => {
    expect(go(0, 1)).toBe('a');
    expect(go(4, 1)).toBe('b');   // une seconde avant « a », où son clic a mené
    expect(go(23, 1)).toBe('c');
    expect(go(37, 1)).toBeNull();
  });

  it('« précédent » relance le moment dépassé, puis remonte au précédent', () => {
    expect(go(30, -1)).toBe('b');
    expect(go(23, -1)).toBe('a');
    expect(go(4, -1)).toBeNull();
  });
});
