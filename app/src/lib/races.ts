// Liste « Mes courses » : filtres. Logique pure, testée (races.test.ts).
import type { IndexDoc } from '@/formats/generated';
import { formatGap, trackLabel } from './format';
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

/** Nom court d'un circuit, nom d'une voiture (le fichier peut donner un numéro). */
export function trackName(race: RaceEntry): string {
  return race.circuit != null ? trackLabel(String(race.circuit)) : race.id;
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

/** Ce que dit mon meilleur tour au survol : l'écart au meilleur tour de la course, comme dans La semaine. */
export function bestLapDetail(gap: number | null | undefined): string {
  return gap == null ? 'Mon meilleur tour' : `Mon meilleur tour. Écart au meilleur tour de la course, pilotes de ma classe : ${formatGap(gap)}`;
}
