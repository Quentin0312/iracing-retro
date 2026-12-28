import { describe, expect, it } from 'vitest';
import {
  bestLapOfWeek,
  bestOvertakes,
  cornerChange,
  cornerChangeText,
  cornerTone,
  LEAD_IN_S,
  mapEvents,
  mistakeTitle,
  momentSegment,
  momentTitle,
  overtakeMark,
  overtakeTitle,
  passageLabel,
  pickVideo,
  summarySegments,
  visitGroups,
  visitsMapTitle,
  weatherRows,
  weekChoices,
  type Visits,
} from './week';
import type { SemaineDoc } from '@/formats/generated';

const src = (path: string) => `/media/${path}`;

describe('cornerTone', () => {
  it('vert plus rapide, rouge plus lent, gris en dessous de 0,1 s', () => {
    expect(cornerTone(-0.31, 8)).toBe('gain');
    expect(cornerTone(0.11, 8)).toBe('loss');
    expect(cornerTone(0.09, 8)).toBe('neutral');
    expect(cornerTone(-0.049, 8)).toBe('neutral');
    expect(cornerTone(null, 8)).toBe('neutral');
    // Une seule course comparée : la couleur d'Une course.
    expect(cornerTone(0.11, 1)).toBe('neutral');
    expect(cornerTone(0.15, 1)).toBe('loss');
  });
});

describe('mes semaines sur un circuit', () => {
  const september = { year: 2026, season: 4, week: 2, start: '2026-09-22', end: '2026-09-28' };
  const december = { year: 2027, season: 1, week: 1, start: '2026-12-15', end: '2026-12-21' };
  const visits: Visits = {
    weeks: [
      { season_week: september, races: ['a', 'b'] },
      { season_week: december, races: ['c'] },
    ],
    since_last: { V1: { gap_s: -0.21, sure: true }, V2: { gap_s: -0.13, sure: false }, V3: { gap_s: 0.24, sure: true } },
  };

  it('n’écrit sur la carte qu’un écart que le hasard n’explique pas, et garde les autres au survol', () => {
    expect(cornerChange(visits, 'V1')).toBe(-0.21);
    expect(cornerChange(visits, 'V2')).toBeNull();
    expect(cornerChange(visits, 'V3')).toBe(0.24);
    expect(cornerChange(visits, 'V4')).toBeNull();
    expect(cornerChangeText(visits, 'V1')).toBe('−0,21\u00a0s par passage depuis le 22 septembre 2026');
    expect(cornerChangeText(visits, 'V2')).toBe('−0,13\u00a0s par passage depuis le 22 septembre 2026, peut-être le hasard');
    expect(cornerChangeText(visits, 'V4')).toBe('trop peu de passages à comparer');
  });

  it('dit dans le titre depuis quand : la semaine d’avant, jamais la première, et s’il n’y a rien de net', () => {
    expect(visitsMapTitle(visits)).toBe('Mes virages depuis le 22 septembre 2026');
    const june = { season_week: { ...september, week: 1, start: '2026-06-23', end: '2026-06-29' }, races: [] };
    expect(visitsMapTitle({ ...visits, weeks: [june, ...visits.weeks] })).toBe('Mes virages depuis le 22 septembre 2026');
    expect(visitsMapTitle({ ...visits, since_last: { V2: { gap_s: -0.13, sure: false } } })).toBe('Mes virages, rien de net depuis le 22 septembre 2026');
    expect(visitsMapTitle({ ...visits, since_last: {} })).toBe('Mes virages'); // rien à comparer ne veut pas dire rien de net
    expect(visitsMapTitle({ ...visits, weeks: [{ season_week: null, races: ['a'] }, { season_week: december, races: ['c'] }] })).toBe('Mes virages depuis la fois d’avant');
  });

  it('regroupe les courses par semaine, sans compter celles que le graphique n’a pas', () => {
    expect(visitGroups(visits, [{ course: 'a' }, { course: 'c' }])).toEqual([
      { label: '22 septembre 2026', count: 1 },
      { label: '15 décembre 2026', count: 1 },
    ]);
  });
});

describe('vidéo d’un moment', () => {
  const clip = { source: 'clip', fichier: 'courses/a/clips/c01.mp4', debut_video_s: 4.3, fin_video_s: 16.3 };
  const full = { source: 'course_entiere', fichier: 'courses/a/course.mp4', debut_video_s: 73.3, fin_video_s: 85.3 };

  it('préfère le clip, sinon la course entière, sinon rien', () => {
    expect(pickVideo([full, clip])).toBe(clip);
    expect(pickVideo([full])).toBe(full);
    expect(pickVideo([])).toBeNull();
    expect(pickVideo(undefined)).toBeNull();
  });

  it('démarre quelques secondes avant le moment, sans reculer avant le début du fichier', () => {
    expect(momentSegment(full, src)).toEqual({ src: '/media/courses/a/course.mp4', videoStart: 0, from: 73.3 - LEAD_IN_S, to: 87.3 });
    expect(momentSegment(full, src, 8).from).toBeCloseTo(65.3);
    expect(momentSegment({ ...clip, debut_video_s: 1.2 }, src).from).toBe(0);
    // Le temps choisi se compte depuis l'action, pas depuis le début du moment, 8 s plus tôt.
    expect(momentSegment({ ...full, peak_video_s: 81.3 }, src, 5).from).toBeCloseTo(76.3);
  });
});

describe('résumé de la semaine', () => {
  it('met les moments bout à bout sur une horloge continue, dans l’ordre du montage', () => {
    const video = (file: string, from: number, to: number) => ({ fichier: file, debut_video_s: from, fin_video_s: to });
    const base = { course: 'c', type: 'battle' as const, kind: 'battle', places_won: 0, side_by_side_s: 0 };
    const segments = summarySegments(
      [
        { ...base, id: 'b', ordre: 2, video: video('b.mp4', 100, 110) },
        { ...base, id: 'a', ordre: 1, video: video('a.mp4', 50, 65) },
        { ...base, id: 'sans', ordre: 3, video: null },
      ],
      src,
    );
    expect(segments).toEqual([
      { src: '/media/a.mp4', videoStart: -50, from: 0, to: 15 },
      { src: '/media/b.mp4', videoStart: 15 - 100, from: 15, to: 25 },
    ]);
    // L'instant 20 de l'horloge est l'instant 105 de la vidéo b : videoStart + 105 = 20.
    expect(segments[1] ? segments[1].videoStart + 105 : null).toBe(20);
  });
});

describe('choix de la semaine', () => {
  const season_week = { year: 2027, season: 1, week: 1, start: '2026-12-15', end: '2026-12-21' };
  const item = { key: 'a', combo: '180-163', visits: 1, season_week, track: 'Oulton Park Circuit', car: 'Ray Formula 1600', from: '2026-12-16', to: '2026-12-19', races: 8 };

  it('dit la saison et la semaine, le circuit en gris, la voiture seulement si le circuit revient', () => {
    expect(weekChoices([item, { ...item, key: 'b', track: 'Red Bull Ring', car: 'Toyota GR86' }]).map((o) => o.detail)).toEqual([
      'Oulton Park · 15 décembre 2026',
      'Red Bull Ring · 15 décembre 2026',
    ]);
    expect(weekChoices([item, { ...item, key: 'b', car: 'Toyota GR86' }]).map((o) => o.detail)).toEqual([
      'Oulton Park · Ray Formula 1600 · 15 décembre 2026',
      'Oulton Park · Toyota GR86 · 15 décembre 2026',
    ]);
    expect(new Set(weekChoices([item, { ...item, key: 'b', to: '2026-12-18T21:30:00' }]).map((o) => o.detail)).size).toBe(2);
    expect(weekChoices([{ ...item, season_week: null }])[0]).toEqual({ id: 'a', label: 'Oulton Park', detail: '' });
  });
});

describe('météo de chaque course', () => {
  const weather = { wind_kmh: 7.0, wind_from_deg: 200, track_c: 19.3, air_c: 18.4, rain_pct: 0 };

  it('donne à chaque course ses propres températures, sans rangée de pluie quand il n’a pas plu', () => {
    const rows = weatherRows([{ x: 1, weather }, { x: 2, weather: { ...weather, track_c: 21.2, air_c: 18.8 } }]);
    expect(rows.map((row) => [row.name, row.values.map((v) => v.text)])).toEqual([
      ['Vent', ['7', '7']],
      ['Piste', ['19°', '21°']],
      ['Air', ['18°', '19°']],
    ]);
  });

  it('montre le ciel de chaque course en icône, et rien pour une course qui ne le connaît pas', () => {
    const [sky] = weatherRows([{ x: 1, weather: { ...weather, sky: 'overcast' } }, { x: 2, weather: { ...weather, sky: null } }]);
    expect(sky).toEqual({ name: 'Ciel', tone: 'sky', values: [{ x: 1, text: 'Couvert', icon: 'sky-overcast' }] });
  });

  it('laisse vide la course dont la température manque', () => {
    const rows = weatherRows([{ x: 1, weather: { ...weather, track_c: null } }, { x: 2, weather }]);
    expect(rows.find((row) => row.name === 'Piste')?.values).toEqual([{ x: 2, text: '19°' }]);
  });
});

describe('libellés', () => {
  it('dit le moment comme le pilote', () => {
    expect(momentTitle({ kind: 'battle', adversaire: 'Peter Harding', tags: [], tour: 6 })).toBe('Bataille avec Peter Harding, tour 6');
    expect(overtakeTitle({ gagne: true, adversaire: 'Simon Fowler', position_avant: 6, position_apres: 5, tour: 1 })).toBe('Je dépasse Simon Fowler, P6 à P5, tour 1');
    expect(overtakeTitle({ gagne: true, adversaire: 'Simon Fowler', position_avant: 6, position_apres: 6, tour: 1 })).toBe('Je dépasse Simon Fowler, tour 1');
    expect(overtakeTitle({ gagne: false, adversaire: 'Keller', position_avant: null, position_apres: null, tour: null })).toBe('Keller me dépasse');
  });

  it('retrouve un passage par sa course et son tour', () => {
    expect(passageLabel({ date: '2026-12-19T17:12:04', tour: 5 })).toMatch(/^sam\. 19 déc\., 17\u00a0h\u00a012, tour 5$/);
    expect(passageLabel({ date: null, tour: 3 })).toBe('tour 3');
  });
});

describe('meilleur tour de la semaine', () => {
  it('prend le plus court et son écart au meilleur de sa course', () => {
    expect(
      bestLapOfWeek([
        { course: 'a', meilleur_tour_s: 105.1, ecart_meilleur_tour_s: 1.2 },
        { course: 'b', meilleur_tour_s: 104.5, ecart_meilleur_tour_s: 0.04 },
        { course: 'c', meilleur_tour_s: null },
      ]),
    ).toEqual({ time: 104.5, gap: 0.04 });
    expect(bestLapOfWeek([])).toBeNull();
  });
});

describe('repères de la carte : dépassements et erreurs', () => {
  const at = { x: 1, y: 2 };
  const overtake = (id: string, course: string, gagne: boolean, t: number, extra: object = {}) => ({
    id, course, gagne, t_s: t, carte: at, position_avant: 2, position_apres: gagne ? 1 : 3, tour: 5, adversaire: 'Søren Holm',
    part_of: null, counted: true, my_reaction: null, avoided_incident: false, ...extra,
  });
  const spin = {
    id: 'a/e4', race: 'a', date: null, kind: 'off_track' as const, lap: 5, start_s: 485, end_s: 510, peak_s: 491,
    corner: 'V3', progress: 0.3, map: at, opponent: null, tags: ['lost_control'], position_before: 2, position_after: 7,
    part_of: null, time_lost_s: 9, videos: [],
  };
  const doc = {
    depassements: {
      liste: [
        overtake('a/e5', 'a', false, 493, { part_of: 'e4', counted: false }),   // pendant ma sortie : la sortie le compte
        overtake('b/e5', 'b', false, 493),                                    // même instant, autre course : vrai dépassement subi
        overtake('a/e2', 'a', true, 382, { part_of: 'e1', counted: false, my_reaction: 'reaction', avoided_incident: true }),   // esquive : montré
        overtake('a/e3', 'a', true, 404, { counted: false, my_reaction: 'none' }),   // il était en difficulté, sans réaction : caché
        overtake('a/e9', 'a', true, 600, { carte: null }),                    // pas placé sur le circuit
      ],
    },
    mistakes: { list: [spin] },
  } as unknown as SemaineDoc;

  it('un dépassement subi pendant mon erreur compte dans l’erreur, la place avant et après fait foi', () => {
    const events = mapEvents(doc);
    expect(events.overtakes.map((o) => o.id)).toEqual(['b/e5', 'a/e2']);
    expect(events.mistakes).toHaveLength(1);
    expect(events.mistakes[0]?.placesLost).toBe(5);
    expect(mistakeTitle(spin, 5)).toBe('Sortie de piste, +9,0\u00a0s, je perds 5 places, tour 5');
  });

  it('une faute qui découle d’une autre se montre dans sa cause', () => {
    const after = { ...spin, id: 'a/e6', kind: 'incident' as const, start_s: 520, part_of: 'a/e4' };
    const d = { depassements: { liste: [] }, mistakes: { list: [spin, after] } } as unknown as SemaineDoc;
    expect(mapEvents(d).mistakes.map((m) => m.mistake.id)).toEqual(['a/e4']);
  });

  it('une sortie de piste sans place perdue et à moins de 1 s n’est pas montrée', () => {
    const small = { ...spin, id: 'c/e1', race: 'c', time_lost_s: 0.4, position_after: 2 };
    const costly = { ...small, id: 'c/e2', start_s: 700, end_s: 720, position_after: 3 };   // une place : montrée
    const d = { depassements: { liste: [] }, mistakes: { list: [small, costly] } } as unknown as SemaineDoc;
    expect(mapEvents(d).mistakes.map((m) => m.mistake.id)).toEqual(['c/e2']);
  });

  it('une esquive se dit comme sur Une course', () => {
    expect(overtakeTitle({ gagne: true, adversaire: 'Søren Holm', position_avant: 4, position_apres: 3, tour: 2, avoided_incident: true })).toBe(
      'J’évite l’incident de Søren Holm, P4 à P3, tour 2',
    );
  });

  it('mes plus beaux dépassements : ceux du montage, parmi ceux de la carte', () => {
    const moment = (id: string) => ({ id, course: 'b', type: 'overtake', kind: 'overtake', ordre: 1, places_won: 1, side_by_side_s: 0 });
    const d = {
      depassements: { liste: [overtake('b/e1', 'b', true, 100), overtake('b/e2', 'b', true, 200), overtake('b/e3', 'b', true, 300, { carte: null })] },
      montage: { moments: [moment('b/e3'), moment('b/e2'), moment('b/e7')] },   // e3 : pas placé sur le circuit ; e7 : une bataille
    } as unknown as SemaineDoc;
    expect(bestOvertakes(d).map((o) => o.id)).toEqual(['b/e2']);
    expect(bestOvertakes({ ...d, montage: null } as unknown as SemaineDoc)).toEqual([]);
  });

  it('un bilan sans erreurs relevées garde tous les dépassements placés', () => {
    const old = { depassements: { liste: [overtake('a/e5', 'a', false, 493)] }, mistakes: null } as unknown as SemaineDoc;
    expect(mapEvents(old)).toEqual({ overtakes: [expect.objectContaining({ id: 'a/e5' })], mistakes: [] });
  });
});

describe('repère d’un dépassement sur la carte', () => {
  it('ne montre jamais une place gagnée quand il n’y en a pas', () => {
    expect(overtakeMark({ gagne: true, position_avant: 6, position_apres: 5 })).toEqual({ shape: 'up', tone: 'gain' });
    expect(overtakeMark({ gagne: false, position_avant: 5, position_apres: 6 })).toEqual({ shape: 'down', tone: 'loss' });
    expect(overtakeMark({ gagne: true, position_avant: 8, position_apres: 7, avoided_incident: true })).toEqual({ shape: 'up', tone: 'gain' });
    expect(overtakeMark({ gagne: true, position_avant: 10, position_apres: 11, avoided_incident: true })).toEqual({ shape: 'diamond', tone: 'muted' });
  });
});
