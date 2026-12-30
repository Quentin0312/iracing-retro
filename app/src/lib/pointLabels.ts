// Placement de ce qui est écrit à côté des points d'un graphique : un écart, ses signes, quelques mots. Chaque
// étiquette se pose de son côté du point (au-dessus ou au-dessous), le plus près possible, là où les courbes la
// traversent le moins ; jamais sur une autre étiquette ni sur un point. Quand la place manque (course longue, écran de
// téléphone), elle se réduit, puis disparaît : les premières demandées passent avant, et le survol garde tout.
// Tout est en pixels. Fonctions pures, testées sans navigateur.

export interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

interface Point {
  x: number;
  y: number;
}

/** Un morceau de courbe, d'un point au suivant. */
export type Segment = readonly [Point, Point];

export interface LabelRequest extends Point {
  id: string;
  side: 'above' | 'below';
  /** Tailles possibles, de la plus complète à la plus réduite. */
  sizes: readonly { width: number; height: number }[];
}

/** La demande, avec sa place. */
export type PlacedLabel<T extends LabelRequest> = T & {
  /** Rang de la taille retenue dans `sizes`. */
  size: number;
  box: Box;
};

/** Entre un point et le bord de son étiquette. */
export const LABEL_GAP = 9;
const APART = 3; // entre deux étiquettes, et entre une étiquette et le point d'un autre tour
const DOT_ROOM = 5; // demi-côté d'un point
const RAISES = [0, 5, 10, 16]; // une étiquette s'écarte un peu de son point pour laisser passer une courbe
const SHIFTS = [0, -0.35, 0.35, -0.7, 0.7, -1, 1]; // ou se décale : au plus, son bord reste au-dessus du point
const LINE_COST = 1.2; // par pixel de courbe sous l'étiquette
const RAISE_COST = 0.9;
const SHIFT_COST = 0.25;

/** Longueur du segment à l'intérieur de la boîte (Liang-Barsky). */
export function lengthInside([a, b]: Segment, box: Box): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  let from = 0;
  let to = 1;
  for (const [towards, room] of [
    [-dx, a.x - box.x0],
    [dx, box.x1 - a.x],
    [-dy, a.y - box.y0],
    [dy, box.y1 - a.y],
  ] as const) {
    if (towards === 0) {
      if (room < 0) return 0;
    } else if (towards < 0) from = Math.max(from, room / towards);
    else to = Math.min(to, room / towards);
  }
  return from < to ? Math.hypot(dx, dy) * (to - from) : 0;
}

const touches = (a: Box, b: Box, apart: number) => a.x0 < b.x1 + apart && b.x0 < a.x1 + apart && a.y0 < b.y1 + apart && b.y0 < a.y1 + apart;

/**
 * Pose les étiquettes dans l'ordre des demandes. `left` et `right` : les bords à ne pas dépasser. En hauteur rien ne
 * les arrête : le graphique leur fait de la place. Une étiquette sans place n'est pas dans le résultat.
 */
export function placePointLabels<T extends LabelRequest>(
  requests: readonly T[],
  { lines, dots, left, right }: { lines: readonly Segment[]; dots: readonly Point[]; left: number; right: number },
): PlacedLabel<T>[] {
  const placed: PlacedLabel<T>[] = [];
  for (const request of requests) {
    const { x, y, side, sizes } = request;
    const others = dots
      .filter((dot) => dot.x !== x || dot.y !== y)
      .map((dot) => ({ x0: dot.x - DOT_ROOM, x1: dot.x + DOT_ROOM, y0: dot.y - DOT_ROOM, y1: dot.y + DOT_ROOM }));
    for (const [size, { width, height }] of sizes.entries()) {
      if (width > right - left) continue;
      let best: { box: Box; cost: number } | null = null;
      for (const raise of RAISES) {
        for (const shift of SHIFTS) {
          const move = shift * Math.max(0, width / 2 - DOT_ROOM);
          const x0 = Math.min(Math.max(left, x + move - width / 2), right - width);
          const y0 = side === 'above' ? y - LABEL_GAP - raise - height : y + LABEL_GAP + raise;
          const box = { x0, x1: x0 + width, y0, y1: y0 + height };
          if (placed.some((other) => touches(box, other.box, APART)) || others.some((dot) => touches(box, dot, 0))) continue;
          const crossed = lines.reduce((sum, line) => sum + lengthInside(line, box), 0);
          const cost = crossed * LINE_COST + raise * RAISE_COST + Math.abs(move) * SHIFT_COST;
          if (best === null || cost < best.cost) best = { box, cost };
        }
      }
      if (best) {
        placed.push({ ...request, size, box: best.box });
        break;
      }
    }
  }
  return placed;
}
