import { describe, expect, it } from 'vitest';
import { ALL, bestLapDetail, filterChoices, filterOptions, filterRaces, trackName, type RaceEntry } from './races';

const race = (id: string, date: string | null, circuit = 'Oulton Park', voiture = 'Ray Formula 1600', categorie = 'FormulaCar', serie_id: number | null = 520): RaceEntry => ({
  id,
  date,
  circuit,
  voiture,
  categorie,
  serie_id,
  moments: 3,
});

const RACES = [
  race('a', '2026-12-19T20:41:07'),
  race('b', '2026-12-14T08:00:00', 'Spa'),
  race('c', '2026-12-13T21:00:00'),
  race('d', '2026-12-08T21:00:00', 'Spa', 'BMW M4 GT3', 'SportsCar', 260),
  race('e', '2025-12-30T21:00:00'),
  race('f', null),
];

describe('filterRaces', () => {
  it('filtre par circuit, voiture, catégorie, série et semaine de course', () => {
    const all = { track: ALL, car: ALL, category: ALL, series: ALL, week: ALL } as const;
    expect(filterRaces(RACES, all)).toHaveLength(6);
    expect(filterRaces(RACES, { ...all, track: 'Spa' }).map((r) => r.id)).toEqual(['b', 'd']);
    expect(filterRaces(RACES, { ...all, car: 'BMW M4 GT3' }).map((r) => r.id)).toEqual(['d']);
    expect(filterRaces(RACES, { ...all, category: 'Voitures de sport' }).map((r) => r.id)).toEqual(['d']);
    expect(filterRaces(RACES, { ...all, series: 'Ray Formula 1600' }).map((r) => r.id)).toEqual(['a', 'b', 'c', 'e', 'f']);
    expect(filterRaces(RACES, { ...all, series: 'Série 260' }).map((r) => r.id)).toEqual(['d']);
    const week = { year: 2027, season: 1, week: 1, start: '2026-12-15', end: '2026-12-21' };
    const dated = RACES.map((r) => (r.id === 'a' ? { ...r, season_week: week } : r));
    expect(filterRaces(dated, { ...all, week: '2027-1-1' }).map((r) => r.id)).toEqual(['a']);
  });

  it('nomme le circuit comme les autres pages : « Oulton Park », sans « Circuit »', () => {
    expect(trackName(race('a', null, 'Oulton Park Circuit'))).toBe('Oulton Park');
  });

  it('dit l’écart au survol du chrono, seulement quand il est connu', () => {
    expect(bestLapDetail(1.08)).toContain('+1,08');
    expect(bestLapDetail(null)).toBe('Mon meilleur tour');
  });

  it('propose chaque circuit une fois, par ordre alphabétique', () => {
    expect(filterOptions(['Spa', 'Oulton Park', 'Spa'], 'Tous').map((o) => o.label)).toEqual(['Tous', 'Oulton Park', 'Spa']);
    expect(filterChoices(['Spa', 'Oulton Park', 'Spa', '']).map((o) => o.label)).toEqual(['Oulton Park', 'Spa']);
  });
});
