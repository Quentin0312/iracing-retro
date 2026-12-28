// Échelles et graduations du composant Chart. Fonctions pures, testées sans navigateur.
// Les règles de la spec y sont câblées : graduations rondes, repères de temps selon la période,
// axe jamais inversé (aucune option ne permet de le retourner).
import { extent } from 'd3-array';
import { scaleTime } from 'd3-scale';
import { timeDay, timeMonday, timeMonth, timeYear, type CountableTimeInterval } from 'd3-time';
import { formatDate, type DateStyle } from './format';
import { periodStart, type Period } from './period';

export interface Tick {
  value: number;
  label: string;
}

export interface Axis {
  /** [plus petit, plus grand] : le plus petit est toujours en bas (ordonnée) ou à gauche (abscisse). */
  domain: [number, number];
  ticks: Tick[];
}

const DAY = 24 * 3600 * 1000;

/** Axe numérique aux graduations rondes (0,5 s, 1 s, 100 points…) qui englobe toutes les valeurs. */
export function linearAxis(
  values: readonly number[],
  format: (value: number) => string,
  options: { tickCount?: number; includeZero?: boolean; integer?: boolean } = {},
): Axis {
  const { tickCount = 4, includeZero = false, integer = false } = options;
  let [min, max] = extent(values);
  if (min === undefined || max === undefined) {
    min = 0;
    max = 1;
  }
  if (includeZero) {
    min = Math.min(min, 0);
    max = Math.max(max, 0);
  }
  if (min === max) {
    // Une seule valeur : on ouvre un intervalle autour pour que le point ne soit pas collé à un bord.
    const pad = integer ? 1 : Math.abs(min) * 0.05 || 1;
    min -= pad;
    max += pad;
  }
  let step = roundStep((max - min) / Math.max(1, tickCount), integer);
  for (;;) {
    const d0 = Math.floor(min / step + 1e-9) * step;
    const d1 = Math.ceil(max / step - 1e-9) * step;
    const ticks: Tick[] = [];
    for (let i = 0; d0 + i * step <= d1 + step * 1e-6; i++) {
      // Arrondi pour effacer les erreurs de virgule flottante (0.30000000000000004).
      const value = Number((d0 + i * step).toPrecision(12));
      ticks.push({ value, label: format(value) });
    }
    // Deux graduations ne portent jamais le même libellé : si l'écriture n'a pas assez de décimales
    // pour ce pas (« 1:32.5 » deux fois), on passe au pas rond suivant.
    const unique = new Set(ticks.map((tick) => tick.label)).size === ticks.length;
    if (unique || ticks.length <= 2) return { domain: [Number(d0.toPrecision(12)), Number(d1.toPrecision(12))], ticks };
    step = roundStep(step * 1.01, integer);
  }
}

/** Plus petit pas « rond » (1, 2 ou 5 × une puissance de 10) au moins égal à `raw`. */
function roundStep(raw: number, integer: boolean): number {
  const power = 10 ** Math.floor(Math.log10(raw));
  const ratio = raw / power;
  const step = (ratio <= 1 ? 1 : ratio <= 2 ? 2 : ratio <= 5 ? 5 : 10) * power;
  return integer ? Math.max(1, step) : step;
}

interface TimeStep {
  interval: CountableTimeInterval;
  style: DateStyle;
}

function stepForSpan(spanMs: number): TimeStep {
  if (spanMs <= 10 * DAY) return { interval: timeDay, style: 'weekday-day' };
  if (spanMs <= 100 * DAY) return { interval: timeMonday, style: 'day-month' };
  if (spanMs <= 3 * 366 * DAY) return { interval: timeMonth, style: 'month-year' };
  return { interval: timeYear, style: 'year' };
}

const PERIOD_STEPS: Record<Exclude<Period, 'all'>, TimeStep> = {
  week: { interval: timeDay, style: 'weekday-day' }, // un repère par jour
  month: { interval: timeMonday, style: 'day-month' }, // un repère par semaine (lundi)
  year: { interval: timeMonth, style: 'month' }, // un repère par mois
};

/**
 * Axe du temps pour une période qui se termine à `end`. Les repères suivent la période :
 * jours pour une semaine, lundis pour un mois, mois pour une année ; pour tout l'historique,
 * le pas s'adapte à la durée couverte par les données.
 * `maxTicks` (selon la largeur disponible) éclaircit les libellés, jamais les données.
 */
export function timeAxis(timestamps: readonly number[], period: Period, end: number, maxTicks = 8): Axis {
  let start = periodStart(period, end);
  let stop = end;
  let step: TimeStep;
  if (start === null) {
    const [first, last] = extent(timestamps);
    if (first === undefined) {
      start = timeMonth.offset(new Date(end), -1).getTime();
    } else {
      // Une marge de chaque côté pour que le premier et le dernier point ne touchent pas le cadre.
      const pad = Math.max((last - first) * 0.04, DAY / 2);
      start = first - pad;
      stop = last + pad;
    }
    step = stepForSpan(stop - start);
  } else {
    step = PERIOD_STEPS[period as Exclude<Period, 'all'>];
  }
  const scale = scaleTime().domain([start, stop]);
  let dates = scale.ticks(step.interval);
  if (dates.length > maxTicks) {
    const every = Math.ceil(dates.length / Math.max(1, maxTicks));
    // On garde les repères les plus récents (on compte depuis la fin).
    dates = dates.filter((_, i) => (dates.length - 1 - i) % every === 0);
  }
  return {
    domain: [start, stop],
    ticks: dates.map((d) => ({ value: d.getTime(), label: formatDate(d, step.style) })),
  };
}

/** Position en pixels d'une valeur : `range` va du bord du plus petit au bord du plus grand. */
export function position(value: number, domain: readonly [number, number], range: readonly [number, number]): number {
  const [d0, d1] = domain;
  const [r0, r1] = range;
  if (d1 === d0) return (r0 + r1) / 2;
  return r0 + ((value - d0) / (d1 - d0)) * (r1 - r0);
}

/** Des numéros qui se suivent et vont ensemble (les courses d'une même semaine) : ils repartent de 1 dans chaque groupe. */
export interface AxisGroup {
  label: string;
  /** Combien de numéros. */
  count: number;
}

export interface PlacedGroup extends AxisGroup {
  /** Son premier numéro, compté depuis le début de l'axe (1, 2, 3…). */
  first: number;
  /** Ses bords, en pixels depuis le début de l'axe. */
  left: number;
  right: number;
}

/**
 * Partage la largeur de l'axe entre les groupes : une colonne de même largeur par numéro, sauf dans un groupe trop
 * court pour son libellé (`labelWidth`), qui prend la place du libellé. Quand tous les libellés ne tiennent pas, les
 * colonnes restent égales.
 */
export function placeGroups(groups: readonly AxisGroup[], width: number, labelWidth: (label: string) => number): PlacedGroup[] {
  const total = groups.reduce((sum, group) => sum + group.count, 0);
  const equal = total > 0 ? width / total : 0;
  const short = new Set<AxisGroup>();
  let column = equal;
  for (;;) {
    const cramped = groups.filter((group) => !short.has(group) && group.count * column < labelWidth(group.label));
    if (cramped.length === 0) break;
    cramped.forEach((group) => short.add(group));
    const others = groups.filter((group) => !short.has(group)).reduce((sum, group) => sum + group.count, 0);
    column = (width - [...short].reduce((sum, group) => sum + labelWidth(group.label), 0)) / Math.max(1, others);
    if (column <= 0) {
      short.clear();
      column = equal;
      break;
    }
  }
  let first = 1;
  let left = 0;
  return groups.map((group) => {
    const right = left + (short.has(group) ? labelWidth(group.label) : group.count * column);
    const placed = { ...group, first, left, right };
    first += group.count;
    left = right;
    return placed;
  });
}

/** Où tombe un numéro, en pixels depuis le début de l'axe : au milieu de sa colonne. */
export function positionInGroup(group: PlacedGroup, value: number): number {
  return group.left + ((value - group.first + 0.5) / group.count) * (group.right - group.left);
}

/** Valeur d'abscisse la plus proche du pointeur, parmi celles qui ont un point. */
export function nearest(sortedValues: readonly number[], target: number): number | null {
  let best: number | null = null;
  for (const value of sortedValues) {
    if (best === null || Math.abs(value - target) < Math.abs(best - target)) best = value;
  }
  return best;
}

/** Un tour plus près que cela de mon tour médian reste toujours sur l'échelle, en secondes. */
const SLOW_MIN_S = 3;
/** Au-delà de ce nombre de fois l'écart habituel de mes tours à mon tour médian, un tour est hors échelle. */
const SLOW_FACTOR = 5;

function median(sorted: readonly number[]): number {
  const mid = Math.floor(sorted.length / 2);
  const high = sorted[mid] ?? 0;
  return sorted.length % 2 === 1 ? high : ((sorted[mid - 1] ?? high) + high) / 2;
}

/**
 * Sépare les tours anormalement lents, qui écraseraient l'échelle de tous les autres. La médiane sert
 * de repère, pas la moyenne : le tour lent ne fausse pas le seuil qui le juge. Un pilote peu régulier
 * (ou un long circuit) a un seuil plus large. Règle d'affichage seulement : elle ne dit pas si le tour est propre.
 */
export function splitSlowLaps<T extends { time: number }>(laps: readonly T[]): { kept: T[]; slow: T[] } {
  const middle = median(laps.map((lap) => lap.time).sort((a, b) => a - b));
  const usual = median(laps.map((lap) => Math.abs(lap.time - middle)).sort((a, b) => a - b));
  const limit = middle + Math.max(SLOW_MIN_S, SLOW_FACTOR * usual);
  return { kept: laps.filter((lap) => lap.time <= limit), slow: laps.filter((lap) => lap.time > limit) };
}
