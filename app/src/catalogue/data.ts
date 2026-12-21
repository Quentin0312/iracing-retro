// Données inventées du catalogue, figées (dates comprises) pour que les captures des tests visuels
// soient identiques d'un jour à l'autre.
import type { ChartPoint, PositionPoint, TimelineItem, TimelineTick } from '@/components';

const DAY = 24 * 3600 * 1000;
/** « Aujourd'hui » du catalogue : samedi 19 décembre 2026, 22 h. */
export const NOW = new Date(2026, 11, 19, 22).getTime();

const daysAgo = (days: number) => NOW - days * DAY;

/** Mon écart au meilleur tour de la course, une course par point, sur six semaines. */
export const gapToBest: ChartPoint[] = [
  [41, 1.21], [39, 1.08], [34, 0.97], [33, 1.02], [27, 0.84], [26, 0.79], [20, 0.71],
  [19, 0.83], [13, 0.62], [12, 0.55], [6, 0.48], [5, 0.52], [3, 0.41], [1, 0.37],
].map(([days, y]) => ({ x: daysAgo(days ?? 0), y: y ?? 0 }));

/** Tour moyen sur les tours propres : moi et le vainqueur de la même course. */
export const myAverageLap: ChartPoint[] = [
  [27, 93.42], [20, 93.1], [13, 92.88], [6, 92.61], [3, 92.4], [1, 92.22],
].map(([days, y]) => ({ x: daysAgo(days ?? 0), y: y ?? 0 }));

export const winnerAverageLap: ChartPoint[] = [
  [27, 92.05], [20, 91.9], [13, 91.84], [6, 91.52], [3, 91.61], [1, 91.4],
].map(([days, y]) => ({ x: daysAgo(days ?? 0), y: y ?? 0 }));

/** Mes temps au tour sur une course de 15 tours (le tour 1 est le départ, le tour 5 une sortie large). */
export const lapTimes: ChartPoint[] = [
  96.4, 92.5, 92.1, 92.0, 94.3, 91.95, 92.115, 91.9, 91.842, 92.2, 92.508, 92.15, 92.7, 92.49, 92.391,
].map((y, index) => ({ x: index + 1, y }));

export interface RaceRow {
  id: string;
  date: number;
  track: string;
  car: string;
  start: number;
  finish: number;
  bestLap: number;
  gapToBest: number | null;
  moments: number;
}

export const races: RaceRow[] = [
  { id: 'r5', date: daysAgo(1), track: 'Oulton Park', car: 'BMW M4 GT3', start: 8, finish: 5, bestLap: 91.842, gapToBest: 0.37, moments: 7 },
  { id: 'r4', date: daysAgo(3), track: 'Oulton Park', car: 'BMW M4 GT3', start: 11, finish: 9, bestLap: 92.01, gapToBest: 0.41, moments: 5 },
  { id: 'r3', date: daysAgo(5), track: 'Oulton Park', car: 'BMW M4 GT3', start: 6, finish: 6, bestLap: 92.117, gapToBest: 0.52, moments: 4 },
  { id: 'r2', date: daysAgo(12), track: 'Spa-Francorchamps', car: 'BMW M4 GT3', start: 14, finish: 10, bestLap: 138.404, gapToBest: -0.08, moments: 9 },
  { id: 'r1', date: daysAgo(13), track: 'Spa-Francorchamps', car: 'BMW M4 GT3', start: 9, finish: 12, bestLap: 138.951, gapToBest: null, moments: 6 },
];

/** Tracé inventé d'un circuit : [avancement, x, y] en mètres. */
export const trackPoints: number[][] = Array.from({ length: 200 }, (_, i) => {
  const a = (2 * Math.PI * i) / 200;
  return [i / 200, 900 * Math.sin(a) + 250 * Math.sin(3 * a), 500 * Math.cos(a) - 500 + 120 * Math.cos(2 * a)];
});

export const trackCars = [
  { id: '1', progress: 0.12, name: 'Lindqvist' },
  { id: '2', progress: 0.1, me: true, name: 'Moi' },
  { id: '3', progress: 0.085, name: 'Keller' },
  { id: '4', progress: 0.55, name: 'Rossi' },
  { id: '5', progress: 0.71, name: 'Ono' },
];

/** Ma position à chaque tour d'une course de 15 tours (0 = la grille). */
export const positions: PositionPoint[] = [8, 7, 8, 8, 8, 7, 6, 5, 5, 5, 5, 5, 5, 5, 5, 5].map((position, lap) => ({ lap, position }));

const LAP = 92.5;
export const timelineTicks: TimelineTick[] = Array.from({ length: 15 }, (_, i) => ({ at: i * LAP, label: i === 0 ? 'Départ' : `Tour ${i + 1}` }));

export const timelineItems: TimelineItem[] = [
  { id: 'm1', kind: 'start', at: 2, start: 2, end: 20, label: 'Départ en P8, tour 1' },
  { id: 'm2', kind: 'overtake', at: 72, start: 66, end: 78, label: 'Je dépasse Brandt, P8 à P7, tour 1' },
  { id: 'm3', kind: 'overtaken', at: 185, start: 180, end: 192, label: 'Ono me dépasse, P7 à P8, tour 2' },
  { id: 'm8', kind: 'passed', at: 330, start: 326, end: 336, label: 'Je passe Ito, en difficulté, P8 à P7, tour 4' },
  { id: 'm4', kind: 'mistake', at: 400, start: 396, end: 410, label: 'Sortie de piste, tour 5' },
  { id: 'm5', kind: 'overtake', at: 535, start: 530, end: 540, label: 'Je dépasse Rossi, P7 à P6, tour 6' },
  { id: 'm6', kind: 'overtake', at: 580, start: 575, end: 585, label: 'Je dépasse Keller, P6 à P5, tour 7' },
  { id: 'm7', kind: 'finish', at: 1400, start: 1395, end: 1410, label: 'Arrivée en P5, tour 15' },
  { id: 'b1', kind: 'battle', at: 150, start: 150, end: 300, label: 'Bataille avec Ono, tours 2 à 4', opponent: 'Ono' },
  { id: 'b2', kind: 'battle', at: 700, start: 700, end: 1200, label: 'Bataille avec Lindqvist, tours 8 à 13', opponent: 'Lindqvist' },
  { id: 'b3', kind: 'battle', at: 1250, start: 1250, end: 1290, label: 'Bataille avec Keller, tour 14', opponent: 'Keller' },
];
