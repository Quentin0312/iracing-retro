// Données inventées du catalogue, figées (dates comprises) pour que les captures des tests visuels
// soient identiques d'un jour à l'autre.
import type { ChartPoint, PositionPoint } from '@/components';
import type { BandMoment, BandPlaces } from '@/lib/player/momentsBand';
import type { Chapter } from '@/lib/player/playerContext';
import type { TimeRange, VideoSegment } from '@/lib/player/playlist';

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
export const raceChapters: Chapter[] = Array.from({ length: 15 }, (_, i) => ({ at: i * LAP, label: `Tour ${i + 1}` }));

/** Une vidéo d'exemple sans fichier : l'image reste noire, ce qui est posé dessus se voit. */
export const raceVideo: VideoSegment[] = [{ src: 'about:blank', videoStart: 0, from: -5, to: 1420 }];
export const raceHighlights: TimeRange[] = [
  { from: -5, to: 20 },
  { from: 60, to: 80 },
  { from: 390, to: 412 },
  { from: 525, to: 590 },
  { from: 1390, to: 1412 },
];

/** Ma place toutes les dix secondes de la même course. */
export const racePlaces: BandPlaces = {
  start: 0,
  step: 10,
  values: Array.from({ length: 142 }, (_, i) => {
    const t = i * 10;
    if (t < 72) return 8;
    if (t < 185) return 7;
    if (t < 330) return 8;
    if (t < 535) return 7;
    return t < 580 ? 6 : 5;
  }),
};

const moment = (id: string, kind: BandMoment['kind'], start: number, at: number, end: number, title: string, laps: string, more: Partial<BandMoment> = {}): BandMoment => ({
  id,
  kind,
  start,
  at,
  end,
  title,
  label: `${title}, ${laps}`,
  ...more,
});

export const raceMoments: BandMoment[] = [
  moment('m1', 'start', 2, 2, 20, 'Départ en P8', 'tour 1'),
  moment('m2', 'overtake', 66, 72, 78, 'Je dépasse Brandt, P8 à P7', 'tour 1', { place: 7.5 }),
  moment('m3', 'overtaken', 180, 185, 192, 'Ono me dépasse, P7 à P8', 'tour 2', { place: 7.5 }),
  moment('m8', 'passed', 326, 330, 336, 'Je passe Ito, en difficulté, P8 à P7', 'tour 4', { place: 7.5 }),
  moment('m4', 'mistake', 396, 400, 410, 'Sortie de piste', 'tour 5'),
  moment('m5', 'overtake', 530, 535, 540, 'Je dépasse Rossi, P7 à P6', 'tour 6', { place: 6.5 }),
  moment('m6', 'overtake', 575, 580, 585, 'Je dépasse Keller, P6 à P5', 'tour 7', { place: 5.5 }),
  moment('m7', 'finish', 1395, 1400, 1410, 'Arrivée en P5', 'tour 15'),
  moment('b1', 'battle', 150, 150, 300, 'Bataille avec Ono', 'tours 2 à 4', { opponent: 'Ono' }),
  moment('b2', 'battle', 700, 700, 1200, 'Bataille avec Lindqvist', 'tours 8 à 13', { opponent: 'Lindqvist' }),
  moment('b3', 'battle', 1250, 1250, 1290, 'Bataille avec Keller', 'tour 14', { opponent: 'Keller' }),
];
