// Placement de ce qui est posé sur une carte du circuit, sans que rien ne se recouvre :
// 1. les repères cliquables (dépassements) passent en premier : quand plusieurs tombent au même
//    endroit (un départ, un virage disputé), ils s'écartent juste assez pour que chacun garde sa
//    propre cible, sans quitter leur coin de piste ; quand la place manque, ils se serrent plutôt que
//    de s'éloigner : l'endroit du repère passe avant la taille de sa cible ;
// 2. les libellés des virages (le numéro dans un cercle, puis « −0,06 s ») se posent ensuite là où il reste
//    de la place : jamais sur la piste, jamais sur un repère, jamais sur un autre libellé, et le plus
//    près possible de leur virage, à l'extérieur de préférence. Un trait relie le virage au libellé, sans jamais
//    couper la piste s'il existe une autre place : on croirait le virage là où il la coupe.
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
const MAX_REACH = 160; // distance maximale d'un libellé à son virage
const MIN_LEADER = 8; // un trait assez long pour se voir et dire à quel virage va le libellé
const CROSSED_MARK_COST = 200;
const SQUEEZE = 3; // un libellé à l'étroit se pose contre la cible d'un repère, sans marge
/** Les places essayées autour d'un virage, de proche en proche. */
const SEARCH_OFFSETS = Array.from({ length: 81 * 81 }, (_, i) => ({ dx: ((i % 81) - 40) * 4, dy: (Math.floor(i / 81) - 40) * 4 })).sort(
  (a, b) => Math.hypot(a.dx, a.dy) - Math.hypot(b.dx, b.dy),
);
/** Un repère ne s'éloigne jamais plus de son vrai point : plus loin, il montrerait un autre endroit du circuit. */
export const MAX_DRIFT = MARK_SPACING;
const MIN_HIT_RADIUS = 5; // deux repères forcés de se serrer gardent chacun au moins cette cible

/** Largeur d'un libellé de virage : le cercle du numéro, puis l'écart s'il est écrit. */
export function labelWidth(value?: string): number {
  return 2 * CORNER_BADGE_RADIUS + 2 * LABEL_PAD + (value === undefined ? 0 : BADGE_GAP + value.length * LABEL_CHAR_WIDTH);
}

/** Un repère à sa place finale, avec le rayon de sa cible : elle ne mord jamais sur le centre d'un autre repère. */
export type SpreadMark<T> = T & { hitRadius: number };

/**
 * Écarte les repères trop proches pour que chacun reste facile à viser. Chacun bouge le moins possible,
 * jamais de plus de MAX_DRIFT de son vrai point, et reste sur le bord de piste où il s'est passé.
 * Trop nombreux pour la place, ils se serrent et leurs cibles rétrécissent.
 */
export function spreadMarks<T extends Point>(
  marks: readonly T[],
  options: { track?: readonly Point[]; trackHalfWidth?: number } = {},
): SpreadMark<T>[] {
  const spacing = MARK_SPACING;
  // Avec la piste : un repère écarté glisse le long de la piste, ou se pose à cheval sur son bord (deux files).
  const track = options.track ? densify(options.track, 2) : [];
  const halfWidth = Math.max(options.trackHalfWidth ?? 0, spacing / 2);
  // Un décalage infime et fixe par repère : des repères alignés s'étalent en groupe, pas en file.
  const out = marks.map((m, i) => ({ ...m, x: m.x + 0.3 * Math.cos(i * 2.399963), y: m.y + 0.3 * Math.sin(i * 2.399963) }));
  const home = marks.map((m) => ({ x: m.x, y: m.y }));
  const stretches = home.map((h) => stretchAround(track, h));
  for (let round = 0; round < 300; round++) {
    let moved = false;
    // Sur la fin, des poussées douces : là où la place manque, l'espace qui reste se partage au lieu d'osciller.
    const softness = round < 200 ? 1 : 0.2;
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
        const push = ((spacing - d) / 2) * softness + 0.01;
        const ux = dx / d;
        const uy = dy / d;
        a.x -= ux * push;
        a.y -= uy * push;
        b.x += ux * push;
        b.y += uy * push;
        moved = true;
      }
    }
    // Rappel vers le vrai point : un groupe s'étale autour de son endroit, sans dériver ; et il reste sur sa portion de piste.
    out.forEach((m, i) => {
      const h = home[i];
      if (!h) return;
      const near = nearest(stretches[i] ?? [], m);
      if (near && (m.x !== h.x || m.y !== h.y)) keepWithin(m, near, halfWidth);
      keepWithin(m, h, MAX_DRIFT);
    });
    if (!moved) break;
  }
  // Un repère qui n'a pas eu à bouger garde exactement son point.
  const settled = out.map((m, i) => {
    const h = home[i];
    return h && Math.hypot(m.x - h.x, m.y - h.y) <= 0.31 ? { ...m, x: h.x, y: h.y } : m;
  });
  return settled.map((m) => {
    const closest = Math.min(...settled.map((o) => (o === m ? Number.POSITIVE_INFINITY : Math.hypot(o.x - m.x, o.y - m.y))));
    return { ...m, hitRadius: Math.max(MIN_HIT_RADIUS, Math.min(MARK_HIT_RADIUS, closest / 2)) };
  });
}

function nearest(points: readonly Point[], to: Point): Point | null {
  let near: Point | null = null;
  let best = Number.POSITIVE_INFINITY;
  for (const p of points) {
    const d = (p.x - to.x) ** 2 + (p.y - to.y) ** 2;
    if (d < best) {
      best = d;
      near = p;
    }
  }
  return near;
}

/** La portion de piste autour d'un repère : la seule où il peut glisser, même si une autre passe tout près. */
function stretchAround(track: readonly Point[], home: Point): Point[] {
  const middle = nearest(track, home);
  if (!middle) return [];
  const at = track.indexOf(middle);
  const portion = [middle];
  for (const way of [1, -1]) {
    let previous = middle;
    let length = 0;
    for (let k = 1; k < track.length; k++) {
      const p = track[(at + way * k + track.length) % track.length];
      if (!p) break;
      length += Math.hypot(p.x - previous.x, p.y - previous.y);
      if (length > MAX_DRIFT) break;
      portion.push(p);
      previous = p;
    }
  }
  return portion;
}

/** Ramène un point (en place) à `max` d'un autre au plus. */
function keepWithin(point: Point, center: Point, max: number): void {
  const dx = point.x - center.x;
  const dy = point.y - center.y;
  const d = Math.hypot(dx, dy);
  if (d <= max) return;
  point.x = center.x + (dx / d) * max;
  point.y = center.y + (dy / d) * max;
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
  /** Son trait coupe la piste, faute d'autre place : une carte dessinée plus grand lui en donnerait. */
  cutsTrack: boolean;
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

/** Le trait d'un libellé : du bord de la piste, du côté `toward` du virage, jusqu'au bord du libellé. */
function leaderEnds(anchor: Point, rect: Rect, toward: Point, trackHalfWidth: number): [Point, Point] {
  const start = { x: anchor.x + toward.x * (trackHalfWidth + 2), y: anchor.y + toward.y * (trackHalfWidth + 2) };
  return [start, { x: Math.max(rect.x - rect.hw, Math.min(start.x, rect.x + rect.hw)), y: Math.max(rect.y - rect.hh, Math.min(start.y, rect.y + rect.hh)) }];
}

interface Candidate {
  rect: Rect;
  cost: number;
  ux: number;
  uy: number;
  /** Son trait coupe la piste : seulement s'il n'y a vraiment pas d'autre place. */
  acrossTrack: boolean;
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

  // La piste et les repères à portée d'un virage : tout le reste est trop loin pour gêner son libellé.
  const around = ({ anchor, width }: LabelRequest) => {
    const near = (margin: number) => (p: Point) => Math.hypot(p.x - anchor.x, p.y - anchor.y) < 1.5 * MAX_REACH + width + margin;
    return { track: track.filter(near(clearTrack)), obstacles: input.obstacles.filter((o) => near(o.r + GAP)(o)) };
  };
  // Un trait qui coupe la piste : le libellé semblerait désigner cet endroit-là.
  const cutsTrack = (start: Point, end: Point, nearby: readonly Point[] = track) => nearby.some((p) => segmentNear(start, end, p, input.trackHalfWidth + 0.5));

  /**
   * La place la plus proche autour du virage, même de biais, dont le trait ne coupe pas la piste ; `squeeze` : de
   * combien de pixels le libellé peut se serrer contre les repères.
   */
  const nearestClear = (label: LabelRequest, taken: readonly Rect[], squeeze: number): Candidate | null => {
    const hw = label.width / 2;
    const hh = (label.height ?? LABEL_HEIGHT) / 2;
    const near = around(label);
    let best: Candidate | null = null;
    for (const { dx, dy } of SEARCH_OFFSETS) {
      const rect = { x: label.anchor.x + dx, y: label.anchor.y + dy, hw, hh };
      const reach = rectPointDistance(rect, label.anchor);
      if (reach < firstReach || (best && reach >= best.cost)) continue;
      if (rect.x - hw < bounds.minX || rect.x + hw > bounds.maxX || rect.y - hh < bounds.minY || rect.y + hh > bounds.maxY) continue;
      if (taken.some((t) => rectsOverlap(rect, t, GAP)) || near.obstacles.some((o) => rectPointDistance(rect, o) < o.r + GAP - squeeze)) continue;
      if (near.track.some((p) => rectPointDistance(rect, p) < clearTrack)) continue;
      const ux = (Math.max(rect.x - hw, Math.min(label.anchor.x, rect.x + hw)) - label.anchor.x) / reach;
      const uy = (Math.max(rect.y - hh, Math.min(label.anchor.y, rect.y + hh)) - label.anchor.y) / reach;
      const [start, end] = leaderEnds(label.anchor, rect, { x: ux, y: uy }, input.trackHalfWidth);
      const cost = reach + CROSSED_MARK_COST * near.obstacles.filter((o) => segmentNear(start, end, o, o.r * 0.7)).length;
      if ((!best || cost < best.cost) && !cutsTrack(start, end, near.track)) best = { rect, cost, ux, uy, acrossTrack: false };
    }
    return best;
  };

  const candidatesOf = (label: LabelRequest): Candidate[] => {
    const hw = label.width / 2;
    const hh = (label.height ?? LABEL_HEIGHT) / 2;
    const near = around(label);
    const list: Candidate[] = [];
    for (let k = 0; k < 32; k++) {
      const angle = (k / 32) * 2 * Math.PI;
      const ux = Math.cos(angle);
      const uy = Math.sin(angle);
      const extent = Math.abs(ux) * hw + Math.abs(uy) * hh;
      for (let d = firstReach; d <= MAX_REACH; d += 4) {
        const rect = { x: label.anchor.x + ux * (d + extent), y: label.anchor.y + uy * (d + extent), hw, hh };
        if (rect.x - hw < bounds.minX || rect.x + hw > bounds.maxX || rect.y - hh < bounds.minY || rect.y + hh > bounds.maxY) continue;
        if (near.track.some((p) => rectPointDistance(rect, p) < clearTrack)) continue;
        if (near.obstacles.some((o) => rectPointDistance(rect, o) < o.r + GAP)) continue;
        // Le plus près possible ; l'extérieur du virage l'emporte à distance presque égale.
        const out = label.outside ? ux * label.outside.x + uy * label.outside.y : 0;
        // Un trait qui passe sur un repère prêterait à confusion : très pénalisé.
        const [start, end] = leaderEnds(label.anchor, rect, { x: ux, y: uy }, input.trackHalfWidth);
        const crossed = near.obstacles.filter((o) => segmentNear(start, end, o, o.r * 0.7)).length;
        list.push({ rect, cost: d - 12 * out + CROSSED_MARK_COST * crossed, ux, uy, acrossTrack: cutsTrack(start, end, near.track) });
        break; // plus loin dans cette direction ne ferait que rallonger le trait
      }
    }
    return list.sort((a, b) => a.cost - b.cost);
  };

  const options = input.labels.map((label) => ({ label, candidates: candidatesOf(label) }));
  const clear = ({ candidates }: { candidates: readonly Candidate[] }) => candidates.filter((c) => !c.acrossTrack).length;
  const order = [...options].sort((a, b) => clear(a) - clear(b));
  const placed = new Map<string, { rect: Rect; ux: number; uy: number }>();
  for (const { label, candidates } of order) {
    const taken = [...placed.values()];
    const isFree = (c: Candidate) => !taken.some((t) => rectsOverlap(c.rect, t.rect, GAP));
    const free = candidates.find((c) => !c.acrossTrack && isFree(c)) ?? nearestClear(label, taken.map((t) => t.rect), 0) ?? nearestClear(label, taken.map((t) => t.rect), SQUEEZE) ?? candidates.find(isFree);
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
    const [start, end] = leaderEnds(label.anchor, rect, { x: p.ux, y: p.uy }, input.trackHalfWidth);
    const len = Math.hypot(end.x - start.x, end.y - start.y);
    const leader = len > 4 ? { x1: start.x, y1: start.y, x2: end.x - ((end.x - start.x) / len) * 2, y2: end.y - ((end.y - start.y) / len) * 2 } : null;
    return [{ id: label.id, x: rect.x, y: rect.y, width: rect.hw * 2, height: rect.hh * 2, leader, cutsTrack: leader !== null && cutsTrack(start, end) }];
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
