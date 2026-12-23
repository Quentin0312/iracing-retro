import { describe, expect, it } from 'vitest';
import { chooseFilter, cornerLabel, facetOptions, filterMoments, groupOf, highlightOf, momentName, momentClip, NO_FILTER, momentSentence, placesOf, trackLabel, type FineMoment } from './moments';
import { ALL } from './races';

const WEEK_1 = { year: 2027, season: 1, week: 1, start: '2026-12-15', end: '2026-12-21' };
const WEEK_13 = { year: 2026, season: 4, week: 13, start: '2026-12-08', end: '2026-12-14' };
const moment = (id: string, more: Partial<FineMoment> = {}): FineMoment => ({
  id, race: 'course', event: id, date: '2026-12-19T17:12:04', season_week: WEEK_1, track: 'Oulton Park', car: 'Ray', type: 'overtake', kind: 'overtake', tags: [],
  counted: true, my_reaction: null, lap: 4, corner: null, opponent: 'Keller', opponent_car_idx: 3, position_before: 6, position_after: 5,
  highlight: null, start_s: 374, end_s: 386, peak_s: 382, video: { path: 'courses/a b/c.mp4', start_s: 74, end_s: 86 }, favorite: false, ...more,
});

describe('textes d’un moment', () => {
  it('dit l’action en toutes lettres au survol, et l’essentiel à côté de la marque', () => {
    expect(momentSentence(moment('a'))).toBe('Je dépasse Keller, P6 à P5');
    expect(momentName(moment('a'))).toBe('Keller');
    expect(momentName(moment('a', { type: 'start', kind: 'start', opponent: null }))).toBe('Départ');
    expect(placesOf(moment('a'))).toEqual({ before: 6, after: 5 });
    expect(placesOf(moment('a', { position_after: 6 }))).toBeNull();
    expect(placesOf(moment('a', { position_after: 8 }))).toBeNull();       // repassé aussitôt : jamais deux places perdues sous une belle action
    expect(momentSentence(moment('a', { position_after: 8 }))).toBe('Je dépasse Keller');
    expect(placesOf(moment('a', { type: 'finish', position_before: null }))).toBe('P5');
  });

  it('écrit le virage par son seul numéro, ou par son nom', () => {
    expect(cornerLabel({ corner: { id: 'V4', name: 'V4' } })).toBe('4');
    expect(cornerLabel({ corner: { id: 'V4', name: 'Druids' } })).toBe('Druids');
    expect(cornerLabel({ corner: null })).toBeNull();
  });

  it('écrit le petit plus en une valeur', () => {
    expect(highlightOf({ kind: 'side_by_side', value: 6.4 })).toMatchObject({ text: '6\u00a0s', icon: 'side-by-side' });
    expect(highlightOf({ kind: 'irating', value: 412 }).text).toBe('+410 iR');
    expect(highlightOf({ kind: 'finish_behind', value: 0.08 })).toMatchObject({ text: '+0,08\u00a0s', tone: 'loss', sentence: 'Arrivée à 0,08\u00a0s' });
    expect(highlightOf({ kind: 'finish_ahead', value: 0.08 })).toMatchObject({ text: '\u22120,08\u00a0s', tone: 'gain' });
  });
});

describe('filtres', () => {
  const list = [
    moment('a', { race: 'r2' }),
    moment('b', { race: 'r1', date: '2026-12-16T21:00:00' }),
    moment('c', { race: 'r0', date: '2026-12-10T21:00:00', season_week: WEEK_13, track: 'Spa', car: 'GR86' }),
    moment('d', { race: 'r', date: null, season_week: null, track: null, car: null }),
  ];

  it('par semaine, circuit, voiture et course', () => {
    const ids = (more: object) => filterMoments(list, { ...NO_FILTER, ...more }).map((m) => m.id);
    expect(ids({})).toEqual(['a', 'b', 'c', 'd']);
    expect(ids({ week: '2027-1-1' })).toEqual(['a', 'b']);
    expect(ids({ track: 'Spa' })).toEqual(['c']);
    expect(ids({ car: 'Ray', race: 'r1' })).toEqual(['b']);
    expect([groupOf({ type: 'start' }), groupOf({ type: 'finish' }), groupOf({ type: 'battle' })]).toEqual(['line', 'line', 'battle']);
  });

  it('une liste propose ce qui existe, la semaine avec sa date', () => {
    expect(facetOptions(list, NO_FILTER, 'week').map((o) => o.id)).toEqual(['2027-1-1', '2026-4-13']);
    expect(facetOptions(list, NO_FILTER, 'week')[0]?.detail).toBeTruthy();
    expect(facetOptions(list, NO_FILTER, 'car').map((o) => o.label)).toEqual(['GR86', 'Ray']);
    expect(facetOptions(list, { ...NO_FILTER, track: 'Oulton Park' }, 'race').map((o) => o.id)).toEqual(['r2', 'r1']);
  });

  it('un choix efface les filtres qui le contredisent, et garde les autres', () => {
    const oulton = { ...NO_FILTER, week: '2027-1-1', track: 'Oulton Park', race: 'r2' };
    expect(chooseFilter(list, oulton, 'track', 'Spa')).toEqual({ ...NO_FILTER, track: 'Spa' });
    expect(chooseFilter(list, oulton, 'race', 'r1')).toEqual({ ...oulton, race: 'r1' });
    expect(chooseFilter(list, oulton, 'track', ALL)).toEqual({ ...oulton, track: ALL });
  });
});

describe('extrait vidéo', () => {
  it('joue l’extrait choisi par le serveur, tel quel', () => {
    expect(momentClip(moment('a'), (p) => `/${p}`)).toEqual({ src: '/courses/a b/c.mp4', from: 74, to: 86 });
  });

  it('nomme le circuit sans le mot « Circuit »', () => {
    expect([trackLabel('Oulton Park Circuit'), trackLabel('Circuit de Spa'), trackLabel(null)]).toEqual(['Oulton Park', 'Circuit de Spa', null]);
  });
});
