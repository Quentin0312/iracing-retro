import { describe, expect, it } from 'vitest';
import { groupBySeasonWeek, seasonWeekDate, seasonWeekKey, seasonWeekLabel, seasonWeekOptions, type SeasonWeek } from './seasonWeek';

const FIRST: SeasonWeek = { year: 2027, season: 1, week: 1, start: '2026-12-15', end: '2026-12-21' };
const BEFORE: SeasonWeek = { year: 2026, season: 4, week: 13, start: '2026-12-08', end: '2026-12-14' };

describe('semaine de course', () => {
  it('s’écrit par sa saison et son numéro, avec le premier jour à part', () => {
    expect(seasonWeekLabel(FIRST)).toBe('Saison 1, semaine 1');
    expect(seasonWeekDate(FIRST)).toBe('15 décembre 2026');
    expect(seasonWeekKey(BEFORE)).toBe('2026-4-13');
  });

  it('propose chaque semaine une fois dans un filtre, la plus récente en haut', () => {
    expect(seasonWeekOptions([BEFORE, null, FIRST, { ...FIRST }])).toEqual([
      { id: '2027-1-1', label: 'Saison 1, semaine 1', detail: '15 décembre 2026' },
      { id: '2026-4-13', label: 'Saison 4, semaine 13', detail: '8 décembre 2026' },
    ]);
  });

  it('groupe la plus récente en haut, sans date en bas, et garde l’ordre reçu', () => {
    const items = [{ id: 'x', w: null }, { id: 'c', w: BEFORE }, { id: 'a', w: { ...FIRST } }, { id: 'b', w: { ...FIRST } }];
    expect(groupBySeasonWeek(items, (i) => i.w).map((g) => [g.key, g.items.map((i) => i.id)])).toEqual([
      ['2027-1-1', ['a', 'b']],
      ['2026-4-13', ['c']],
      ['none', ['x']],
    ]);
  });
});
