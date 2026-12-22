// Placement de ce qui est posé sur une carte du circuit, sans que rien ne se recouvre :
// 1. les repères cliquables (dépassements) passent en premier : quand plusieurs tombent au même
//    endroit (un départ, un virage disputé), ils s'écartent juste assez pour que chacun garde sa
//    propre cible, sans quitter leur coin de piste ;
// 2. les libellés des virages (le numéro dans un cercle, puis « −0,06 s ») se posent ensuite là où il reste
//    de la place : jamais sur la piste, jamais sur un repère, jamais sur un autre libellé, et le plus
//    près possible de leur virage, à l'extérieur de préférence. Un trait relie le virage au libellé.
// Tout se calcule en pixels de l'appli (unités de texte) : la carte convertit ensuite à son échelle.
// Fonctions pures, testées sans navigateur.

export interface Point {
  x: number;
  y: number;
}

/** Rayon de la cible cliquable d'un repère, en pixels. */
export const MARK_HIT_RADIUS = 10;
/** Écart minimal entre les centres de deux repères : leurs cibles ne se chevauchent jamais. */
export const MARK_SPACING = 2 * MARK_HIT_RADIUS;
/** Libellé d'un virage : texte à chasse fixe de 12 px (JetBrains Mono, 0,6 em par caractère). */
export const LABEL_CHAR_WIDTH = 7.2;
/** Cercle autour du numéro du virage (deux chiffres y tiennent) : il le sépare de l'écart à côté. */
export const CORNER_BADGE_RADIUS = 10;
export const LABEL_HEIGHT = 2 * CORNER_BADGE_RADIUS;
export const LABEL_PAD = 3; // marge cliquable autour du libellé
export const BADGE_GAP = 5; // entre le cercle et l'écart
const GAP = 3; // écart minimal entre un libellé et ce qu'il ne doit pas toucher
const MAX_REACH = 160;
const MIN_LEADER = 8; // un trait assez long pour se voir et dire à quel virage va le libellé // distance maximale d'un libellé à son virage
const MAX_DRIFT = 5 * MARK_SPACING; // un repère ne s'éloigne jamais plus de son vrai point

/** Largeur d'un libellé de virage : le cercle du numéro, puis l'écart. */
export function labelWidth(value: string): number {
  return 2 * CORNER_BADGE_RADIUS + BADGE_GAP + value.length * LABEL_CHAR_WIDTH + 2 * LABEL_PAD;
}

/**
 * Écarte les repères trop proches pour que chacun reste facile à viser. Chacun bouge le moins
 * possible, et jamais de plus de MAX_DRIFT de son vrai point.
 */
export function spreadMarks<T extends Point>(
  marks: readonly T[],
  options: { spacing?: number; track?: readonly Point[]; trackHalfWidth?: number } = {},
): T[] {
  const spacing = options.spacing ?? MARK_SPACING;
  // Avec la piste : un repère écarté glisse le long de la piste au lieu d'en sortir.
  const track = options.track ? densify(options.track, 2) : [];
  const halfWidth = options.trackHalfWidth ?? 0;
  // Un décalage infime et fixe par repère : des repères alignés s'étalent en groupe, pas en file.
  const out = marks.map((m, i) => ({ ...m, x: m.x + 0.3 * Math.cos(i * 2.399963), y: m.y + 0.3 * Math.sin(i * 2.399963) }));
  const home = marks.map((m) => ({ x: m.x, y: m.y }));
  for (let round = 0; round < 300; round++) {
    let moved = false;
    for (let i = 0; i < out.length; i++) {
      const a = out[i];
      if (!a) continue;
      for (let j = i + 1; j < out.length; j++) {
        const b = out[j];
        if (!b) continue;
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let d = Math.hypot(dx, dy);
        if (d >= spacing - 1e-6) continue;
        if (d < 1e-6) {
          // Même point : une direction fixe par paire (angle d'or), pour un résultat stable.
          const angle = (i * 7 + j * 13) * 2.399963;
          dx = Math.cos(angle);
          dy = Math.sin(angle);
          d = 1;
        }
        const push = (spacing - d) / 2 + 0.01;
        const ux = dx / d;
        const uy = dy / d;
        a.x -= ux * push;
        a.y -= uy * push;
        b.x += ux * push;
        b.y += uy * push;
        moved = true;
      }
    }
    // Rappel vers le vrai point : un groupe s'étale autour de son endroit, sans dériver ; et il reste sur la piste.
    for (let i = 0; i < out.length; i++) {
      const m = out[i];
      const h = home[i];
      if (!m || !h) continue;
      if (track.length > 0 && (m.x !== h.x || m.y !== h.y)) {
        let near = track[0] ?? m;
        let best = Number.POSITIVE_INFINITY;
        for (const p of track) {
          const d = (p.x - m.x) ** 2 + (p.y - m.y) ** 2;
          if (d < best) {
            best = d;
            near = p;
          }
        }
        const off = Math.sqrt(best);
        if (off > halfWidth) {
          m.x = near.x + ((m.x - near.x) / off) * halfWidth;
          m.y = near.y + ((m.y - near.y) / off) * halfWidth;
        }
      }
      const dx = m.x - h.x;
      const dy = m.y - h.y;
      const d = Math.hypot(dx, dy);
      if (d > MAX_DRIFT) {
        m.x = h.x + (dx / d) * MAX_DRIFT;
        m.y = h.y + (dy / d) * MAX_DRIFT;
      }
    }
    if (!moved) break;
  }
  // Un repère qui n'a pas eu à bouger garde exactement son point.
  return out.map((m, i) => {
    const h = home[i];
    return h && Math.hypot(m.x - h.x, m.y - h.y) <= 0.31 ? { ...m, x: h.x, y: h.y } : m;
  });
}

export interface LabelRequest {
  id: string;
  /** Le virage : son apex, sur l'axe de la piste. */
  anchor: Point;
  /** Direction de l'extérieur du virage (vecteur unité), si la piste y tourne franchement. */
  outside?: Point | null;
  width: number;
  height?: number;
}

export interface PlacedLabel {
  id: string;
  /** Centre du libellé. */
  x: number;
  y: number;
  width: number;
  height: number;
  /** Trait du bord de la piste jusqu'au libellé ; absent si le libellé touche presque la piste. */
  leader: { x1: number; y1: number; x2: number; y2: number } | null;
}

export interface Obstacle extends Point {
  r: number;
}

export interface LabelLayoutInput {
  /** Axe de la piste, points rapprochés (une boucle). */
  track: readonly Point[];
  /** Demi-largeur du trait de la piste. */
  trackHalfWidth: number;
  /** Ce que les libellés ne recouvrent jamais : repères (déjà écartés), flèche du sens de la course… */
  obstacles: readonly Obstacle[];
  labels: readonly LabelRequest[];
  /** Le cadre de la carte : un libellé y reste entier. */
  bounds: { minX: number; minY: number; maxX: number; maxY: number };
}

interface Rect {
  x: number;
  y: number;
  hw: number;
  hh: number;
}

function rectPointDistance(r: Rect, p: Point): number {
  const dx = Math.max(Math.abs(p.x - r.x) - r.hw, 0);
  const dy = Math.max(Math.abs(p.y - r.y) - r.hh, 0);
  return Math.hypot(dx, dy);
}

function rectsOverlap(a: Rect, b: Rect, gap: number): boolean {
  return Math.abs(a.x - b.x) < a.hw + b.hw + gap && Math.abs(a.y - b.y) < a.hh + b.hh + gap;
}

/** Vrai si le segment [p, q] passe à moins de r du point c. */
function segmentNear(p: Point, q: Point, c: Point, r: number): boolean {
  const vx = q.x - p.x;
  const vy = q.y - p.y;
  const len2 = vx * vx + vy * vy || 1;
  const t = Math.max(0, Math.min(1, ((c.x - p.x) * vx + (c.y - p.y) * vy) / len2));
  return Math.hypot(p.x + t * vx - c.x, p.y + t * vy - c.y) < r;
}

/** Densifie l'axe de la piste (un point tous les `step` pixels au plus), pour mesurer sa distance aux libellés. */
export function densify(track: readonly Point[], step = 3): Point[] {
  const out: Point[] = [];
  for (let i = 0; i < track.length; i++) {
    const a = track[i];
    const b = track[(i + 1) % track.length];
    if (!a || !b) continue;
    const n = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / step));
    for (let k = 0; k < n; k++) out.push({ x: a.x + ((b.x - a.x) * k) / n, y: a.y + ((b.y - a.y) * k) / n });
  }
  return out;
}

interface Candidate {
  rect: Rect;
  cost: number;
  ux: number;
  uy: number;
}

/**
 * Pose chaque libellé à l'endroit libre le plus proche de son virage. Les plus contraints (le moins
 * de places libres) passent d'abord, pour que les virages serrés (une chicane) trouvent leur place.
 */
export function placeLabels(input: LabelLayoutInput): PlacedLabel[] {
  const track = densify(input.track);
  const clearTrack = input.trackHalfWidth + GAP;
  const firstReach = input.trackHalfWidth + MIN_LEADER + GAP;
  const { bounds } = input;

  const candidatesOf = (label: LabelRequest): Candidate[] => {
    const hw = label.width / 2;
    const hh = (label.height ?? LABEL_HEIGHT) / 2;
    const list: Candidate[] = [];
    for (let k = 0; k < 32; k++) {
      const angle = (k / 32) * 2 * Math.PI;
      const ux = Math.cos(angle);
      const uy = Math.sin(angle);
      const extent = Math.abs(ux) * hw + Math.abs(uy) * hh;
      for (let d = firstReach; d <= MAX_REACH; d += 4) {
        const rect = { x: label.anchor.x + ux * (d + extent), y: label.anchor.y + uy * (d + extent), hw, hh };
        if (rect.x - hw < bounds.minX || rect.x + hw > bounds.maxX || rect.y - hh < bounds.minY || rect.y + hh > bounds.maxY) continue;
        if (track.some((p) => rectPointDistance(rect, p) < clearTrack)) continue;
        if (input.obstacles.some((o) => rectPointDistance(rect, o) < o.r + GAP)) continue;
        // Le plus près possible ; l'extérieur du virage l'emporte à distance presque égale.
        const out = label.outside ? ux * label.outside.x + uy * label.outside.y : 0;
        // Un trait qui passe sur un repère prêterait à confusion : très pénalisé.
        const leaderStart = { x: label.anchor.x + ux * (input.trackHalfWidth + 2), y: label.anchor.y + uy * (input.trackHalfWidth + 2) };
        const leaderEnd = { x: rect.x - ux * extent, y: rect.y - uy * extent };
        const crossed = input.obstacles.filter((o) => segmentNear(leaderStart, leaderEnd, o, o.r * 0.7)).length;
        // De même un trait qui enjambe un autre bout de piste : le libellé semblerait désigner celui-là.
        const acrossTrack = track.some((p) => segmentNear(leaderStart, leaderEnd, p, input.trackHalfWidth * 0.5));
        list.push({ rect, cost: d - 12 * out + 200 * crossed + (acrossTrack ? 300 : 0), ux, uy });
        break; // plus loin dans cette direction ne ferait que rallonger le trait
      }
    }
    return list.sort((a, b) => a.cost - b.cost);
  };

  const options = input.labels.map((label) => ({ label, candidates: candidatesOf(label) }));
  const order = [...options].sort((a, b) => a.candidates.length - b.candidates.length);
  const placed = new Map<string, { rect: Rect; ux: number; uy: number }>();
  for (const { label, candidates } of order) {
    const taken = [...placed.values()];
    const free = candidates.find((c) => !taken.some((t) => rectsOverlap(c.rect, t.rect, GAP)));
    if (free) {
      placed.set(label.id, free);
      continue;
    }
    // Plus de place libre près du virage : on s'éloigne (au-delà de la portée habituelle) plutôt que de recouvrir.
    const far = farthestFree(label, input, track, clearTrack, taken.map((t) => t.rect));
    if (far) placed.set(label.id, far);
  }

  return input.labels.flatMap((label) => {
    const p = placed.get(label.id);
    if (!p) return [];
    const { rect } = p;
    // Le trait part du bord de la piste et s'arrête juste avant le texte.
    const start = { x: label.anchor.x + p.ux * (input.trackHalfWidth + 2), y: label.anchor.y + p.uy * (input.trackHalfWidth + 2) };
    const ex = Math.max(rect.x - rect.hw, Math.min(start.x, rect.x + rect.hw));
    const ey = Math.max(rect.y - rect.hh, Math.min(start.y, rect.y + rect.hh));
    const len = Math.hypot(ex - start.x, ey - start.y);
    const leader = len > 4 ? { x1: start.x, y1: start.y, x2: ex - ((ex - start.x) / len) * 2, y2: ey - ((ey - start.y) / len) * 2 } : null;
    return [{ id: label.id, x: rect.x, y: rect.y, width: rect.hw * 2, height: rect.hh * 2, leader }];
  });
}

function farthestFree(
  label: LabelRequest,
  input: LabelLayoutInput,
  track: readonly Point[],
  clearTrack: number,
  taken: readonly Rect[],
): { rect: Rect; ux: number; uy: number } | null {
  const hw = label.width / 2;
  const hh = (label.height ?? LABEL_HEIGHT) / 2;
  const { bounds } = input;
  let best: { rect: Rect; ux: number; uy: number; d: number } | null = null;
  for (let k = 0; k < 64; k++) {
    const angle = (k / 64) * 2 * Math.PI;
    const ux = Math.cos(angle);
    const uy = Math.sin(angle);
    for (let d = clearTrack; d < 1000; d += 4) {
      const rect = { x: label.anchor.x + ux * d, y: label.anchor.y + uy * d, hw, hh };
      if (rect.x - hw < bounds.minX || rect.x + hw > bounds.maxX || rect.y - hh < bounds.minY || rect.y + hh > bounds.maxY) break;
      if (track.some((p) => rectPointDistance(rect, p) < clearTrack)) continue;
      if (input.obstacles.some((o) => rectPointDistance(rect, o) < o.r + GAP)) continue;
      if (taken.some((t) => rectsOverlap(rect, t, GAP))) continue;
      if (!best || d < best.d) best = { rect, ux, uy, d };
      break;
    }
  }
  return best;
}

/** Ce qui se recouvre encore (pour les tests) : libellé sur piste, sur repère, sur libellé, repères trop proches. */
export function collisions(
  input: LabelLayoutInput,
  labels: readonly PlacedLabel[],
  marks: readonly Point[] = [],
): string[] {
  const track = densify(input.track);
  const problems: string[] = [];
  const rects = labels.map((l) => ({ id: l.id, rect: { x: l.x, y: l.y, hw: l.width / 2, hh: l.height / 2 } }));
  for (const { id, rect } of rects) {
    if (track.some((p) => rectPointDistance(rect, p) < input.trackHalfWidth)) problems.push(`${id} sur la piste`);
    if (input.obstacles.some((o) => rectPointDistance(rect, o) < o.r)) problems.push(`${id} sur un repère`);
  }
  rects.forEach((a, i) =>
    rects.slice(i + 1).forEach((b) => {
      if (rectsOverlap(a.rect, b.rect, 0)) problems.push(`${a.id} sur ${b.id}`);
    }),
  );
  marks.forEach((a, i) =>
    marks.slice(i + 1).forEach((b, j) => {
      if (Math.hypot(a.x - b.x, a.y - b.y) < MARK_SPACING - 0.5) problems.push(`repères ${i} et ${i + j + 1} trop proches`);
    }),
  );
  return problems;
}
