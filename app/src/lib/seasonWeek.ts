// Saison et semaine de course d'iRacing : écriture, ordre et regroupement. La semaine d'une date est
// calculée par le serveur (iretro/season.py, champ `season_week`) : rien n'est déduit ici.
import type { FilterOption } from '@/components';
import type { MomentsViewDoc } from '@/formats/generated';
import { formatDate } from './format';

export type SeasonWeek = NonNullable<MomentsViewDoc['moments'][number]['season_week']>;

/** « Saison 1, semaine 1 ». */
export const seasonWeekLabel = ({ season, week }: SeasonWeek): string => `Saison ${season}, semaine ${week}`;

/** Le premier jour, à écrire en gris à côté : « 15 décembre 2026 ». Son année distingue deux saisons 1. */
export const seasonWeekDate = ({ start }: SeasonWeek): string => formatDate(new Date(`${start}T00:00:00`), 'day-month-year-long');

/** Ce qui désigne une semaine (valeur d'un filtre, clé d'une liste) : « 2027-1-1 ». */
export const seasonWeekKey = ({ year, season, week }: SeasonWeek): string => `${year}-${season}-${week}`;

/** Les semaines d'un filtre (`FilterMenu`), chacune une fois, la plus récente en haut, son premier jour en gris. */
export function seasonWeekOptions(weeks: readonly (SeasonWeek | null | undefined)[]): FilterOption[] {
  return groupBySeasonWeek(weeks, (week) => week).flatMap(({ key, week }) => (week ? [{ id: key, label: seasonWeekLabel(week), detail: seasonWeekDate(week) }] : []));
}

export interface SeasonWeekGroup<T> {
  key: string;
  /** `null` : ce qui n'a pas de date. */
  week: SeasonWeek | null;
  items: T[];
}

/** Groupe par semaine de course, la plus récente en haut, sans date en bas ; l'ordre reçu est gardé dans chaque groupe. */
export function groupBySeasonWeek<T>(items: readonly T[], weekOf: (item: T) => SeasonWeek | null | undefined): SeasonWeekGroup<T>[] {
  const groups = new Map<string, SeasonWeekGroup<T>>();
  for (const item of items) {
    const week = weekOf(item) ?? null;
    const key = week ? seasonWeekKey(week) : 'none';
    const group = groups.get(key) ?? { key, week, items: [] };
    group.items.push(item);
    groups.set(key, group);
  }
  return [...groups.values()].sort((a, b) => (b.week?.start ?? '').localeCompare(a.week?.start ?? ''));
}
