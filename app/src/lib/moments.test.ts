import { describe, expect, it } from 'vitest';
import { cornerLabel, filterMoments, groupOf, highlightOf, momentName, momentClip, momentSections, momentSentence, placesOf, trackLabel, type FineMoment } from './moments';
import { ALL } from './races';

const NOW = new Date('2026-12-20T10:00:00').getTime();
const moment = (id: string, more: Partial<FineMoment> = {}): FineMoment => ({
  id, race: 'course', event: id, date: '2026-12-19T17:12:04', season_week: null, track: 'Oulton Park', car: 'Ray', type: 'overtake', kind: 'overtake', tags: [],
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
  it('par circuit, voiture, période et préférés ; sans date, seulement « Tout »', () => {
    const list = [moment('a', { favorite: true }), moment('b', { track: 'Spa' }), moment('c', { date: '2026-11-01T10:00:00' }), moment('d', { date: null })];
    const ids = (more: object) => filterMoments(list, { track: ALL, car: ALL, period: 'all', favorites: false, ...more }, NOW).map((m) => m.id);
    expect(ids({})).toEqual(['a', 'b', 'c', 'd']);
    expect(ids({ track: 'Spa' })).toEqual(['b']);
    expect(ids({ period: 'week' })).toEqual(['a', 'b']);
    expect(ids({ favorites: true })).toEqual(['a']);
    expect([groupOf({ type: 'start' }), groupOf({ type: 'finish' }), groupOf({ type: 'battle' })]).toEqual(['line', 'line', 'battle']);
  });
});

describe('rubriques', () => {
  it('une par semaine et par circuit, dans l’ordre reçu', () => {
    const list = [moment('a'), moment('b', { track: 'Spa' }), moment('c'), moment('d', { date: '2026-12-10T10:00:00' })];
    expect(momentSections(list, NOW).map((s) => [s.track, s.items.map((m) => m.id)])).toEqual([['Oulton Park', ['a', 'c']], ['Spa', ['b']], ['Oulton Park', ['d']]]);
  });
});

describe('extrait vidéo', () => {
  it('quelques secondes avant l’action et après, sans passer le début du fichier', () => {
    const at = (start_s: number, end_s: number) => momentClip(moment('a', { video: { path: 'x.mp4', start_s, end_s } }), (p) => `/${p}`, 5);
    expect(at(74, 86)).toEqual({ src: '/x.mp4', from: 69, to: 88 });
    expect(at(2, 12)).toEqual({ src: '/x.mp4', from: 0, to: 14 });
  });

  it('nomme le circuit sans le mot « Circuit »', () => {
    expect([trackLabel('Oulton Park Circuit'), trackLabel('Circuit de Spa'), trackLabel(null)]).toEqual(['Oulton Park', 'Circuit de Spa', null]);
  });
});
