import { describe, expect, it } from 'vitest';
import { ALL, filterOptions, filterRaces, groupByWeek, raceTime, type RaceEntry } from './races';

const race = (id: string, date: string | null, circuit = 'Oulton Park', voiture = 'Ray Formula 1600', categorie = 'FormulaCar', serie_id: number | null = 520): RaceEntry => ({
  id,
  date,
  circuit,
  voiture,
  categorie,
  serie_id,
  moments: 3,
});

// Dimanche 20 décembre 2026, 10 h : la semaine en cours a commencé le lundi 14.
const NOW = new Date('2026-12-20T10:00:00').getTime();
const RACES = [
  race('a', '2026-12-19T20:41:07'),
  race('b', '2026-12-14T08:00:00', 'Spa'),
  race('c', '2026-12-13T21:00:00'),
  race('d', '2026-12-08T21:00:00', 'Spa', 'BMW M4 GT3', 'SportsCar', 260),
  race('e', '2025-12-30T21:00:00'),
  race('f', null),
];

describe('groupByWeek', () => {
  it('groupe du lundi au dimanche, la semaine en cours en premier', () => {
    const groups = groupByWeek(RACES, raceTime, NOW);
    expect(groups.map((g) => g.label)).toEqual([
      'Cette semaine',
      'Semaine du 7 décembre',
      'Semaine du 29 décembre 2025',
      'Date inconnue',
    ]);
    expect(groups.map((g) => g.items.map((r) => r.id))).toEqual([['a', 'b'], ['c', 'd'], ['e'], ['f']]);
  });
});

describe('filterRaces', () => {
  it('filtre par circuit, voiture et période', () => {
    const all = { track: ALL, car: ALL, category: ALL, series: ALL, period: 'all' } as const;
    expect(filterRaces(RACES, all, NOW)).toHaveLength(6);
    expect(filterRaces(RACES, { ...all, track: 'Spa' }, NOW).map((r) => r.id)).toEqual(['b', 'd']);
    expect(filterRaces(RACES, { ...all, car: 'BMW M4 GT3' }, NOW).map((r) => r.id)).toEqual(['d']);
    expect(filterRaces(RACES, { ...all, category: 'Voitures de sport' }, NOW).map((r) => r.id)).toEqual(['d']);
    expect(filterRaces(RACES, { ...all, series: 'Ray Formula 1600' }, NOW).map((r) => r.id)).toEqual(['a', 'b', 'c', 'e', 'f']);
    expect(filterRaces(RACES, { ...all, series: 'Série 260' }, NOW).map((r) => r.id)).toEqual(['d']);
    expect(filterRaces(RACES, { ...all, period: 'week' }, NOW).map((r) => r.id)).toEqual(['a', 'b', 'c']);
  });

  it('propose chaque circuit une fois, par ordre alphabétique', () => {
    expect(filterOptions(['Spa', 'Oulton Park', 'Spa'], 'Tous').map((o) => o.label)).toEqual(['Tous', 'Oulton Park', 'Spa']);
  });
});
