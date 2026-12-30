// Un tour vu de près, sur la carte : où passe la voiture, ce que son pilote fait des pédales, ses rapports.
// Tout est en mètres, x vers l'est et y vers le bas de l'écran (le nord est en haut), et se lit à un avancement sur le tour.
// Fonctions pures, testées sans navigateur.
import type { RaceViewDoc } from '@/formats/generated';
import type { Point } from './labelLayout';

export type Driving = NonNullable<RaceViewDoc['driving']>;
export type DrivenLap = Driving['laps'][number];
export type TrackEdges = NonNullable<Driving['edges']>;
export type Phase = NonNullable<DrivenLap['phases'][number]['kind']>;
type Column = readonly (number | null)[] | null;

/** Un trajet autour du circuit : une place tous les `step` mètres d'avancement, `null` où elle n'est pas connue. */
export interface Path {
  points: readonly (Point | null)[];
  step: number;
  /** Longueur du tour, en avancement. */
  length: number;
}

export function lapPath(lap: Pick<DrivenLap, 'x_m' | 'y_m'>, driving: Pick<Driving, 'step_m' | 'length_m'>): Path {
  const points = (lap.x_m ?? []).map((x, i) => {
    const y = lap.y_m?.[i];
    return x == null || y == null ? null : { x, y: -y };
  });
  return { points, step: driving.step_m, length: driving.length_m };
}

/** Ramène un avancement dans le tour : 10 m avant la ligne, c'est la fin du tour. */
export const onLap = (m: number, length: number) => ((m % length) + length) % length;

/** Entre quelles deux valeurs d'une colonne tombe un avancement ; après la dernière vient la première, le tour est une boucle. */
function between(m: number, step: number, count: number, length: number): { i: number; j: number; share: number } {
  const at = onLap(m, length);
  const i = Math.min(Math.floor(at / step), count - 1);
  const last = i === count - 1;
  return { i, j: last ? 0 : i + 1, share: (at - i * step) / (last ? length - i * step : step) };
}

const mix = (a: number, b: number, share: number) => a + (b - a) * share;

/** Où est la voiture à cet avancement ; `null` si on ne le sait pas. */
export function placeAt({ points, step, length }: Path, m: number): Point | null {
  if (points.length === 0) return null;
  const { i, j, share } = between(m, step, points.length, length);
  const [a, b] = [points[i], points[j]];
  return a && b ? { x: mix(a.x, b.x, share), y: mix(a.y, b.y, share) } : null;
}

/** Une voie du tour (vitesse, pédale) à cet avancement. */
export function valueAt(column: Column, { step, length }: Pick<Path, 'step' | 'length'>, m: number): number | null {
  if (!column || column.length === 0) return null;
  const { i, j, share } = between(m, step, column.length, length);
  const [a, b] = [column[i], column[j]];
  return a == null || b == null ? null : mix(a, b, share);
}

/** La direction de la marche, en vecteur unité ; `null` si on ne la sait pas. */
export function headingAt(path: Path, m: number): Point | null {
  const [a, b] = [placeAt(path, m - path.step), placeAt(path, m + path.step)];
  if (!a || !b) return null;
  const length = Math.hypot(b.x - a.x, b.y - a.y);
  return length > 0 ? { x: (b.x - a.x) / length, y: (b.y - a.y) / length } : null;
}

/** Un point d'un trait à dessiner : sa place, la direction de la marche, et la pédale enfoncée (de 0 à 1). */
export interface Node extends Point {
  heading: Point;
  pressure: number | null;
}

/** Un trait du tour, coupé là où la place manque, avec ses deux bouts exacts. */
export function nodesOf(path: Path, from: number, to: number, pressure: Column = null): Node[][] {
  const stops = [from];
  for (let k = Math.floor(from / path.step) + 1; k * path.step < to; k++) stops.push(k * path.step);
  stops.push(to);
  const parts: Node[][] = [[]];
  for (const m of stops) {
    const [at, heading] = [placeAt(path, m), headingAt(path, m)];
    if (at && heading) parts.at(-1)?.push({ ...at, heading, pressure: valueAt(pressure, path, m) });
    else parts.push([]);
  }
  return parts.filter((part) => part.length > 1);
}

/** Ce que montre la carte : le mètre au centre, et combien de mètres tiennent dans un pixel. */
export interface View extends Point {
  scale: number;
}

export interface Size {
  width: number;
  height: number;
}

/** Un point du circuit à l'écran, en pixels depuis le coin de la carte. */
export const toScreen = (view: View, size: Size, at: Point): Point => ({ x: (at.x - view.x) / view.scale + size.width / 2, y: (at.y - view.y) / view.scale + size.height / 2 });

/** Et l'inverse : le point du circuit sous un pixel. */
export const fromScreen = (view: View, size: Size, at: Point): Point => ({ x: (at.x - size.width / 2) * view.scale + view.x, y: (at.y - size.height / 2) * view.scale + view.y });

/** La vue la plus grande où tiennent ces points, avec une marge en pixels ; `closest` : pas plus près que ça. */
export function viewOf(points: readonly Point[], size: Size, margin: number, closest = 0): View {
  const [xs, ys] = [points.map((p) => p.x), points.map((p) => p.y)];
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const scale = Math.max((maxX - minX) / Math.max(size.width - 2 * margin, 1), (maxY - minY) / Math.max(size.height - 2 * margin, 1), closest);
  return { x: (minX + maxX) / 2, y: (minY + maxY) / 2, scale };
}

/** Une vue entre deux autres, pour glisser de l'une à l'autre : ce qu'on va regarder ne sort pas de l'image en route. */
export function viewBetween(a: View, b: View, share: number): View {
  const scale = a.scale * (b.scale / a.scale) ** share;
  const moved = Math.abs(a.scale - b.scale) < 1e-9 ? share : (a.scale - scale) / (a.scale - b.scale);
  return { x: mix(a.x, b.x, moved), y: mix(a.y, b.y, moved), scale };
}

export type Project = (at: Point) => Point;

/** Le tracé d'une suite de points à l'écran. */
export const trace = (points: readonly Point[]) => points.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('');

/** Le même tracé, sans angles : la courbe passe au milieu de chaque segment. `closed` : elle revient à son départ. */
export function smoothTrace(points: readonly Point[], closed = false): string {
  const middle = (a: Point, b: Point) => `${((a.x + b.x) / 2).toFixed(1)} ${((a.y + b.y) / 2).toFixed(1)}`;
  const all = closed ? [...points, ...points.slice(0, 2)] : points;
  const [first, second] = all;
  if (!first || !second) return '';
  const curves = all.slice(1, -1).map((p, i) => `Q${p.x.toFixed(1)} ${p.y.toFixed(1)} ${middle(p, all[i + 2] ?? p)}`);
  const last = all.at(-1) ?? second;
  return closed ? `M${middle(first, second)}${curves.join('')}Z` : `M${first.x.toFixed(1)} ${first.y.toFixed(1)}L${middle(first, second)}${curves.join('')}L${last.x.toFixed(1)} ${last.y.toFixed(1)}`;
}

/** Un trait dont l'épaisseur suit la pédale : le contour à remplir, `width` en pixels. */
export function ribbon(nodes: readonly Node[], project: Project, width: (pressure: number | null) => number): string {
  const sides = nodes.map(({ heading, pressure, ...at }) => {
    const { x, y } = project(at);
    const half = width(pressure) / 2;
    return [
      { x: x + heading.y * half, y: y - heading.x * half },
      { x: x - heading.y * half, y: y + heading.x * half },
    ] as const;
  });
  return `${trace([...sides.map(([left]) => left), ...sides.map(([, right]) => right).reverse()])}Z`;
}

/** Le point du tour le plus proche d'un endroit, et à combien de mètres. */
export function nearestOn(path: Path, to: Point): { m: number; away: number } | null {
  let best: { m: number; away: number } | null = null;
  path.points.forEach((a, i) => {
    const last = i === path.points.length - 1;
    const b = path.points[last ? 0 : i + 1];
    if (!a || !b) return;
    const [dx, dy] = [b.x - a.x, b.y - a.y];
    const share = Math.max(0, Math.min(1, ((to.x - a.x) * dx + (to.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
    const away = Math.hypot(a.x + dx * share - to.x, a.y + dy * share - to.y);
    if (!best || away < best.away) best = { m: i * path.step + share * (last ? path.length - i * path.step : path.step), away };
  });
  return best;
}

export interface CornerAt {
  id: string;
  /** Point le plus lent, en mètres depuis la ligne. */
  apex: number;
}

const BEFORE_M = 40; // la ligne droite avant le premier geste
const AFTER_M = 60; // et après le plein gaz retrouvé
const BLIND_BEFORE_M = 120; // sans freinage ni lever de pied
const FARTHEST_BEFORE_M = 350; // un geste plus loin que ça n'ouvre pas ce virage
const LEAST_AFTER_M = 90;
const MOST_AFTER_M = 260;
const FULL_THROTTLE = 0.95;

/**
 * Ce qu'il faut voir de chaque virage, en avancement : du geste qui l'ouvre (le frein, sinon le lever de pied) au plein gaz
 * retrouvé, sans aller jusqu'au geste qui ouvre le suivant. Le début peut tomber avant la ligne (négatif), la fin après.
 */
export function cornerSpans(lap: Pick<DrivenLap, 'phases' | 'throttle'>, corners: readonly CornerAt[], path: Pick<Path, 'step' | 'length'>): Map<string, readonly [number, number]> {
  const { length } = path;
  const turns = corners.map(({ id, apex }, i) => {
    const previous = corners[(i + corners.length - 1) % corners.length];
    const room = Math.min(FARTHEST_BEFORE_M, (previous && onLap(apex - previous.apex, length)) || length);
    const gestures = lap.phases.map(({ kind, from_m: from }) => ({ kind, back: onLap(apex - from, length) })).filter(({ back }) => back < room);
    const nearest = (kind: Phase) => gestures.filter((gesture) => gesture.kind === kind).sort((a, b) => a.back - b.back)[0]?.back;
    return { id, apex, opens: apex - (nearest('braking') ?? nearest('trail_braking') ?? nearest('off_throttle') ?? Math.min(BLIND_BEFORE_M, room)) };
  });
  return new Map(
    turns.map(({ id, apex, opens }, i) => {
      const next = turns[(i + 1) % turns.length];
      const until = apex + ((next && onLap(next.opens - apex, length)) || length);
      let end = apex + MOST_AFTER_M;
      for (let m = apex; m < apex + MOST_AFTER_M - AFTER_M; m += path.step) {
        if ([m, m + AFTER_M / 2].every((at) => (valueAt(lap.throttle, path, at) ?? 0) >= FULL_THROTTLE)) {
          end = m + AFTER_M;
          break;
        }
      }
      return [id, [opens - BEFORE_M, Math.min(Math.max(end, apex + LEAST_AFTER_M), Math.max(until, apex + BEFORE_M))] as const];
    }),
  );
}

/** Le virage à ouvrir quand on clique à cet avancement : celui qu'on y prend, sinon celui dont on est le plus près. */
export function cornerNear(spans: ReadonlyMap<string, readonly [number, number]>, corners: readonly CornerAt[], m: number, length: number): string | null {
  const away = ({ id, apex }: CornerAt) => {
    const [from, to] = spans.get(id) ?? [apex, apex];
    const inside = onLap(m - from, length) <= to - from;
    const toApex = Math.min(onLap(m - apex, length), onLap(apex - m, length));
    return inside ? toApex / length : 1 + Math.min(onLap(from - m, length), onLap(m - to, length)) / length;
  };
  return [...corners].sort((a, b) => away(a) - away(b))[0]?.id ?? null;
}

/** Ce qui se passe à un avancement : le tronçon qui le contient. */
export function spanAt<T extends { from_m: number; to_m: number }>(spans: readonly T[], m: number): T | undefined {
  return spans.find((span) => m >= span.from_m && m < span.to_m);
}

export interface Bubble extends Point {
  id: string;
  /** Du trait jusqu'à la bulle. */
  leader: { x1: number; y1: number; x2: number; y2: number };
}

export interface Box extends Point {
  halfWidth: number;
  halfHeight: number;
}

const BUBBLE_GAP = 3;
const REACHES = [8, 14, 22, 32, 44]; // du trait au bord de la bulle, le plus près d'abord
const SLIDES = [0, 8, -8, 16, -16, 26, -26]; // un peu avant ou après, quand la place manque

/**
 * Pose les bulles de rapport à côté du trait, au plus près de l'endroit où le rapport est engagé, sans couvrir ni la
 * trajectoire, ni une autre bulle, ni un nom de virage. Dans l'ordre reçu : la dernière sans place n'est pas montrée.
 */
export function placeBubbles(
  marks: readonly { id: string; at: Point; heading: Point }[],
  { line, boxes, size, radius, clear }: { line: readonly Point[]; boxes: readonly Box[]; size: Size; radius: number; clear: number },
): Bubble[] {
  const placed: Bubble[] = [];
  const free = (p: Point) =>
    p.x >= radius + 1 && p.x <= size.width - radius - 1 && p.y >= radius + 1 && p.y <= size.height - radius - 1 &&
    placed.every((b) => Math.hypot(b.x - p.x, b.y - p.y) >= 2 * radius + BUBBLE_GAP) &&
    boxes.every((b) => Math.hypot(Math.max(Math.abs(p.x - b.x) - b.halfWidth, 0), Math.max(Math.abs(p.y - b.y) - b.halfHeight, 0)) >= radius + BUBBLE_GAP) &&
    line.every((q) => Math.hypot(q.x - p.x, q.y - p.y) >= radius + clear);
  for (const { id, at, heading } of marks) {
    let best: Bubble | null = null;
    for (const reach of REACHES) {
      for (const slide of SLIDES) {
        for (const side of [1, -1]) {
          if (best) continue;
          const away = radius + reach;
          const p = { x: at.x + heading.x * slide + heading.y * side * away, y: at.y + heading.y * slide - heading.x * side * away };
          if (!free(p)) continue;
          const d = Math.hypot(p.x - at.x, p.y - at.y);
          best = { id, ...p, leader: { x1: at.x, y1: at.y, x2: p.x + ((at.x - p.x) / d) * radius, y2: p.y + ((at.y - p.y) / d) * radius } };
        }
      }
    }
    if (best) placed.push(best);
  }
  return placed;
}

const TIP_AWAY = 16; // de l'endroit lu au coin de la bulle d'aide

/** De quel côté de l'endroit lu poser l'aide, pour cacher le moins possible de la trajectoire et rester dans la carte. */
export function placeTip(at: Point, line: readonly Point[], size: Size, tip: Size): { right: boolean; below: boolean } {
  const sides = [
    { right: true, below: true },
    { right: false, below: true },
    { right: true, below: false },
    { right: false, below: false },
  ].map(({ right, below }) => {
    const [x, y] = [right ? at.x + TIP_AWAY : at.x - TIP_AWAY - tip.width, below ? at.y + TIP_AWAY : at.y - TIP_AWAY - tip.height];
    const outside = Math.max(0, -x, x + tip.width - size.width) + Math.max(0, -y, y + tip.height - size.height);
    return { right, below, hidden: outside * 1000 + line.filter((p) => p.x > x && p.x < x + tip.width && p.y > y && p.y < y + tip.height).length };
  });
  const { right, below } = sides.reduce((best, side) => (side.hidden < best.hidden ? side : best));
  return { right, below };
}
