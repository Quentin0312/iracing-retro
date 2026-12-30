// Une vue du circuit dont on s'approche : des mètres aux pixels, le tracé d'une ligne, la place des bulles et de l'aide.
// Fonctions pures, testées sans navigateur.
import type { Node, TrackPicture } from './drivenLap';
import { segmentCrosses, segmentNear, type Point } from './labelLayout';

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
  return { x: a.x + (b.x - a.x) * moved, y: a.y + (b.y - a.y) * moved, scale };
}

const FINE_ENOUGH = 1.25; // une image agrandie d'un quart paraît nette encore, et la finesse au-dessus pèse quatre fois plus

/**
 * Les images de la photo à montrer dans une vue, des plus grossières aux plus fines : celles qu'on y voit, jusqu'à la finesse
 * de l'écran (`density` : ses pixels par pixel de la page). Les grossières restent dessous : elles tiennent la place des fines
 * pendant qu'elles arrivent.
 */
export function picturesOf(pictures: readonly TrackPicture[], view: View, size: Size, density: number): TrackPicture[] {
  const levels = [...new Set(pictures.map(({ m_per_px }) => m_per_px))].sort((a, b) => b - a);
  const enough = levels.find((level) => level <= (FINE_ENOUGH * view.scale) / density) ?? levels.at(-1) ?? 0;
  return pictures
    .filter(({ m_per_px, left_m, top_m, width_m, height_m }) => {
      const [from, to] = [toScreen(view, size, { x: left_m, y: -top_m }), toScreen(view, size, { x: left_m + width_m, y: height_m - top_m })];
      return m_per_px >= enough && from.x < size.width && from.y < size.height && to.x > 0 && to.y > 0;
    })
    .sort((a, b) => b.m_per_px - a.m_per_px);
}

const px = (p: Point) => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`;

/** Le tracé d'une suite de points à l'écran. */
export const trace = (points: readonly Point[]) => points.map((p, i) => `${i === 0 ? 'M' : 'L'}${px(p)}`).join('');

/** Le contour fermé d'une suite de points, sans angles : la courbe passe au milieu de chaque segment. */
export function smoothLoop(points: readonly Point[]): string {
  const middle = (i: number) => {
    const [a, b] = [points[i % points.length], points[(i + 1) % points.length]];
    return a && b ? px({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }) : '';
  };
  return points.length < 3 ? '' : `M${middle(points.length - 1)}${points.map((p, i) => `Q${px(p)} ${middle(i)}`).join('')}Z`;
}

/** Un trait dont l'épaisseur suit la pédale : le contour à remplir, `width` en pixels. */
export function ribbon(nodes: readonly Node[], project: (at: Point) => Point, width: (pressure: number | null) => number): string {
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

/** Un trait, de la trajectoire à ce qu'il désigne. */
export interface Leader {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface Bubble extends Point {
  id: string;
  leader: Leader;
}

export interface Box extends Point {
  halfWidth: number;
  halfHeight: number;
}

const BUBBLE_GAP = 3;
const REACHES = [8, 14, 22, 32, 44]; // du trait au bord de la bulle, le plus près d'abord
const CLOSE = 3; // les places où l'on voit encore d'un coup d'œil à quel endroit va la bulle
const SLIDES = [0, 8, -8, 16, -16, 26, -26]; // un peu avant ou après, quand la place manque

/**
 * Pose les bulles de rapport à côté du trait, au plus près de l'endroit où le rapport est engagé, sans couvrir ni la
 * trajectoire, ni une autre bulle, ni un nom de virage ; ni croiser un trait (`links` : ceux des noms), tant qu'une autre
 * place existe. Dans l'ordre reçu : la dernière sans place n'est pas montrée. `close` : tout près, ou pas du tout.
 */
export function placeBubbles(
  marks: readonly { id: string; at: Point; heading: Point; close?: boolean }[],
  { line, boxes, links = [], size, radius, clear }: { line: readonly Point[]; boxes: readonly Box[]; links?: readonly Leader[]; size: Size; radius: number; clear: number },
): Bubble[] {
  const placed: Bubble[] = [];
  const inside = (p: Point) => p.x > radius && p.x < size.width - radius && p.y > radius && p.y < size.height - radius;
  const free = (p: Point) =>
    inside(p) &&
    placed.every((b) => Math.hypot(b.x - p.x, b.y - p.y) >= 2 * radius + BUBBLE_GAP) &&
    boxes.every((b) => Math.hypot(Math.max(Math.abs(p.x - b.x) - b.halfWidth, 0), Math.max(Math.abs(p.y - b.y) - b.halfHeight, 0)) >= radius + BUBBLE_GAP) &&
    line.every((q) => Math.hypot(q.x - p.x, q.y - p.y) >= radius + clear);
  for (const { id, at, heading, close = false } of marks) {
    const spots = (close ? REACHES.slice(0, CLOSE) : REACHES).flatMap((reach) =>
      SLIDES.flatMap((slide) =>
        [1, -1].map((side) => {
          const away = side * (radius + reach);
          return { x: at.x + heading.x * slide + heading.y * away, y: at.y + heading.y * slide - heading.x * away };
        }),
      ),
    );
    const untangled = (p: Point) =>
      links.every(({ x1, y1, x2, y2 }) => !segmentNear({ x: x1, y: y1 }, { x: x2, y: y2 }, p, radius)) &&
      boxes.every((b) => !segmentCrosses(at, p, { ...b, hw: b.halfWidth, hh: b.halfHeight })) &&
      placed.every((b) => !segmentNear(at, p, b, radius));
    const p = spots.find((spot) => free(spot) && untangled(spot)) ?? spots.find(free);
    if (!p) continue;
    const d = Math.hypot(p.x - at.x, p.y - at.y);
    placed.push({ id, ...p, leader: { x1: at.x, y1: at.y, x2: p.x + ((at.x - p.x) / d) * radius, y2: p.y + ((at.y - p.y) / d) * radius } });
  }
  return placed;
}

/** Où poser l'aide : du côté de l'endroit lu qui cache le moins de la trajectoire, sans jamais dépasser de la carte en largeur. */
export function placeTip(at: Point, line: readonly Point[], size: Size, tip: Size, away: number): { left?: number; right?: number; top?: number; bottom?: number } {
  const sides = [
    { right: true, below: true },
    { right: false, below: true },
    { right: true, below: false },
    { right: false, below: false },
  ].map((side) => {
    const [x, y] = [side.right ? at.x + away : at.x - away - tip.width, side.below ? at.y + away : at.y - away - tip.height];
    const outside = Math.max(0, -x, x + tip.width - size.width) + Math.max(0, -y, y + tip.height - size.height);
    return { side, hidden: outside * line.length + line.filter((p) => p.x > x && p.x < x + tip.width && p.y > y && p.y < y + tip.height).length };
  });
  const { right, below } = sides.reduce((best, one) => (one.hidden < best.hidden ? one : best)).side;
  const inside = (start: number) => Math.max(0, Math.min(start, size.width - tip.width));
  return {
    ...(right ? { left: inside(at.x + away) } : { right: inside(size.width - at.x + away) }),
    ...(below ? { top: at.y + away } : { bottom: size.height - at.y + away }),
  };
}
