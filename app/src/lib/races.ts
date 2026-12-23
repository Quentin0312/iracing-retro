// Liste « Mes courses » : filtres et regroupement par semaine. Logique pure, testée (races.test.ts).
import { timeMonday } from 'd3-time';
import type { IndexDoc } from '@/formats/generated';
import { formatDate } from './format';
import { seasonWeekKey } from './seasonWeek';

export type RaceEntry = IndexDoc['courses'][number];

/** Filtre « tous » d'une liste (circuit, voiture). */
export const ALL = '*';

export interface RaceFilters {
  track: string;
  car: string;
  category: string;
  series: string;
  /** Une semaine de course (`seasonWeekKey`), ou `ALL`. */
  week: string;
}

// Noms des séries d'iRacing par identifiant (`serie_id`) : le replay ne donne que l'identifiant
// (docs/format-course.md), le nom viendra de l'API iRacing. En attendant, cette table, à compléter
// au fil des séries courues ; une série absente s'affiche « Série <identifiant> ».
const SERIES_NAMES: Record<number, string> = {
  520: 'Ray Formula 1600',
};

/** Nom de la série de la course ; vide si l'identifiant n'est pas connu du fichier. */
export function seriesName(race: RaceEntry): string {
  if (race.serie_id == null) return '';
  return SERIES_NAMES[race.serie_id] ?? `Série ${race.serie_id}`;
}

// Catégories d'iRacing (WeekendInfo.Category), dites en français ; une inconnue reste telle quelle.
const CATEGORY_LABELS: Record<string, string> = {
  Road: 'Route',
  Formula: 'Monoplaces',
  SportsCar: 'Voitures de sport',
  FormulaCar: 'Monoplaces',
  Oval: 'Ovale',
  DirtRoad: 'Terre, route',
  DirtOval: 'Terre, ovale',
};

/** Catégorie iRacing d'une course ou d'une semaine, en français ; vide si elle n'est pas connue. */
export function categoryName({ categorie: category }: { categorie?: string | null | undefined }): string {
  return category ? (CATEGORY_LABELS[category] ?? category) : '';
}

/** Date d'une course en millisecondes ; `null` si elle n'est pas connue. */
export function raceTime(race: RaceEntry): number | null {
  if (!race.date) return null;
  const t = new Date(race.date).getTime();
  return Number.isNaN(t) ? null : t;
}

/** Nom affiché d'un circuit ou d'une voiture (le fichier peut donner un numéro). */
export function trackName(race: RaceEntry): string {
  return race.circuit != null ? String(race.circuit) : race.id;
}

export function carName(race: RaceEntry): string {
  return race.voiture != null ? String(race.voiture) : '';
}

/** Les choix d'une liste de filtre, par ordre alphabétique, précédés de « tous ». */
export function filterOptions(values: readonly string[], all: string): { id: string; label: string }[] {
  const unique = [...new Set(values.filter((v) => v !== ''))].sort((a, b) => a.localeCompare(b, 'fr'));
  return [{ id: ALL, label: all }, ...unique.map((v) => ({ id: v, label: v }))];
}

/** Les mêmes choix pour `FilterMenu`, qui se passe de « tous » : une croix enlève le filtre. */
export const filterChoices = (values: readonly string[]): { id: string; label: string }[] => filterOptions(values, '').slice(1);

/** Les courses qui passent les filtres. */
export function filterRaces(races: readonly RaceEntry[], filters: RaceFilters): RaceEntry[] {
  return races.filter(
    (race) =>
      (filters.track === ALL || trackName(race) === filters.track) &&
      (filters.car === ALL || carName(race) === filters.car) &&
      (filters.category === ALL || categoryName(race) === filters.category) &&
      (filters.series === ALL || seriesName(race) === filters.series) &&
      (filters.week === ALL || (race.season_week != null && seasonWeekKey(race.season_week) === filters.week)),
  );
}

export interface WeekGroup<T> {
  /** Lundi de la semaine (millisecondes) ; `null` pour ce qui n'a pas de date. */
  start: number | null;
  /** « Cette semaine », « Semaine du 7 décembre ». */
  label: string;
  items: T[];
}

/** Des courses, ou ce qui s'y est passé, groupés par semaine (du lundi au dimanche), la plus récente en haut. */
export function groupByWeek<T>(items: readonly T[], time: (item: T) => number | null, now: number): WeekGroup<T>[] {
  const thisWeek = timeMonday.floor(new Date(now)).getTime();
  const thisYear = new Date(now).getFullYear();
  const groups = new Map<number | null, T[]>();
  const sorted = [...items].sort((a, b) => (time(b) ?? -Infinity) - (time(a) ?? -Infinity));
  for (const item of sorted) {
    const t = time(item);
    const key = t === null ? null : timeMonday.floor(new Date(t)).getTime();
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return [...groups.entries()].map(([start, list]) => ({
    start,
    label:
      start === null
        ? 'Date inconnue'
        : start === thisWeek
          ? 'Cette semaine'
          : `Semaine du ${formatDate(start, new Date(start).getFullYear() === thisYear ? 'day-month-long' : 'day-month-year-long')}`,
    items: list,
  }));
}
