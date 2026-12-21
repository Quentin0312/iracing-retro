// Période affichée par un graphique dans le temps : semaine, mois, année ou tout l'historique.
import { timeDay } from 'd3-time';

export type Period = 'week' | 'month' | 'year' | 'all';

export const PERIODS: readonly { id: Period; label: string }[] = [
  { id: 'week', label: 'Semaine' },
  { id: 'month', label: 'Mois' },
  { id: 'year', label: 'Année' },
  { id: 'all', label: 'Tout' },
];

/** Début de la période qui se termine à `end` (null pour tout l'historique). */
export function periodStart(period: Period, end: number): number | null {
  const endDate = new Date(end);
  switch (period) {
    // Fenêtres en jours : « un mois avant » le 31 mars n'existe pas (31 février) et ferait sauter des courses.
    case 'week':
      return timeDay.offset(endDate, -7).getTime();
    case 'month':
      return timeDay.offset(endDate, -30).getTime();
    case 'year':
      return timeDay.offset(endDate, -365).getTime();
    case 'all':
      return null;
  }
}

/** Garde les éléments dont la date tombe dans la période qui se termine à `end`. */
export function filterByPeriod<T>(items: readonly T[], date: (item: T) => number, period: Period, end: number): T[] {
  const start = periodStart(period, end);
  return items.filter((item) => {
    const t = date(item);
    return t <= end && (start === null || t >= start);
  });
}

/**
 * Période par défaut adaptée aux données : la plus courte qui montre assez de points pour lire
 * une tendance (au moins `minPoints`), sinon tout l'historique.
 */
export function defaultPeriod(timestamps: readonly number[], end: number, minPoints = 4): Period {
  for (const period of ['week', 'month', 'year'] as const) {
    if (filterByPeriod(timestamps, (t) => t, period, end).length >= minPoints) return period;
  }
  return 'all';
}
