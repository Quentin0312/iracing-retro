// Placement de ce qui est posé sur une carte du circuit, sans que rien ne se recouvre :
// 1. les repères cliquables (dépassements) passent en premier : quand plusieurs tombent au même
//    endroit (un départ, un virage disputé), ils s'écartent juste assez pour que chacun garde sa
//    propre cible, sans quitter leur coin de piste ; quand la place manque, ils se serrent plutôt que
//    de s'éloigner : l'endroit du repère passe avant la taille de sa cible ;
// 2. les libellés des virages (le numéro dans un cercle, puis « −0,06 s ») se posent ensuite là où il reste
//    de la place : jamais sur la piste, jamais sur un repère, jamais sur un autre libellé, et le plus
//    près possible de leur virage, à l'extérieur de préférence. Un trait relie le virage au libellé, sans jamais
//    couper la piste ni passer sur un autre libellé s'il existe une autre place : on croirait le virage là où il
//    la coupe, et le libellé barré ne se lirait plus.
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
export function segmentNear(p: Point, q: Point, c: Point, r: number): boolean {
  const vx = q.x - p.x;
  const vy = q.y - p.y;
  const len2 = vx * vx + vy * vy || 1;
  const t = Math.max(0, Math.min(1, ((c.x - p.x) * vx + (c.y - p.y) * vy) / len2));
  return Math.hypot(p.x + t * vx - c.x, p.y + t * vy - c.y) < r;
}

/** Vrai si le segment [p, q] traverse le rectangle : la part du segment qui se trouve entre ses bords n'est pas vide. */
export function segmentCrosses(p: Point, q: Point, box: { x: number; y: number; hw: number; hh: number }): boolean {
  let [from, to] = [0, 1];
  for (const [at, move, half] of [
    [p.x - box.x, q.x - p.x, box.hw],
    [p.y - box.y, q.y - p.y, box.hh],
  ] as const) {
    if (move === 0 && Math.abs(at) >= half) return false;
    if (move === 0) continue;
    const [one, other] = [(-half - at) / move, (half - at) / move];
    from = Math.max(from, Math.min(one, other));
    to = Math.min(to, Math.max(one, other));
  }
  return from < to;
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

const CELL = 32; // côté d'un carreau, en pixels

/**
 * La piste rangée par carreaux. Rend la question « un de ses points, dans ce cadre élargi de `margin`, passe-t-il ce test ? »,
 * sans parcourir tout le tour à chaque fois : autour d'un virage, des milliers de places s'essaient.
 */
function trackGrid(track: readonly Point[]) {
  const cells = new Map<string, Point[]>();
  for (const p of track) {
    const key = `${Math.floor(p.x / CELL)},${Math.floor(p.y / CELL)}`;
    const cell = cells.get(key);
    if (cell) cell.push(p);
    else cells.set(key, [p]);
  }
  return ({ x, y, hw, hh }: Rect, margin: number, test: (p: Point) => boolean): boolean => {
    for (let column = Math.floor((x - hw - margin) / CELL); column <= (x + hw + margin) / CELL; column++) {
      for (let row = Math.floor((y - hh - margin) / CELL); row <= (y + hh + margin) / CELL; row++) {
        if (cells.get(`${column},${row}`)?.some(test)) return true;
      }
    }
    return false;
  };
}

/** Le trait d'un libellé : du bord de la piste, du côté `toward` du virage, jusqu'au bord du libellé. */
function leaderEnds(anchor: Point, rect: Rect, toward: Point, trackHalfWidth: number): [Point, Point] {
  const start = { x: anchor.x + toward.x * (trackHalfWidth + 2), y: anchor.y + toward.y * (trackHalfWidth + 2) };
  return [start, { x: Math.max(rect.x - rect.hw, Math.min(start.x, rect.x + rect.hw)), y: Math.max(rect.y - rect.hh, Math.min(start.y, rect.y + rect.hh)) }];
}

/** Une place : le libellé, et la direction dans laquelle part son trait. */
interface Spot {
  rect: Rect;
  ux: number;
  uy: number;
}

interface Candidate extends Spot {
  cost: number;
  /** Son trait coupe la piste : seulement s'il n'y a vraiment pas d'autre place. */
  acrossTrack: boolean;
}

interface Place extends Spot {
  cost: number;
  /** Jusqu'au repère le plus proche, en pixels. */
  room: number;
}

/**
 * Pose chaque libellé à l'endroit libre le plus proche de son virage. Les plus contraints (le moins
 * de places libres) passent d'abord, pour que les virages serrés (une chicane) trouvent leur place.
 */
export function placeLabels(input: LabelLayoutInput): PlacedLabel[] {
  const passes = trackGrid(densify(input.track));
  const clearTrack = input.trackHalfWidth + GAP;
  const firstReach = input.trackHalfWidth + MIN_LEADER + GAP;
  const { bounds } = input;
  const inBounds = ({ x, y, hw, hh }: Rect) => x - hw >= bounds.minX && x + hw <= bounds.maxX && y - hh >= bounds.minY && y + hh <= bounds.maxY;
  const onTrack = (rect: Rect) => passes(rect, clearTrack, (p) => rectPointDistance(rect, p) < clearTrack);
  // Un trait qui coupe la piste : le libellé semblerait désigner cet endroit-là.
  const cutsTrack = (start: Point, end: Point) => {
    const [box, near] = [{ x: (start.x + end.x) / 2, y: (start.y + end.y) / 2, hw: Math.abs(end.x - start.x) / 2, hh: Math.abs(end.y - start.y) / 2 }, input.trackHalfWidth + 0.5];
    return passes(box, near, (p) => segmentNear(start, end, p, near));
  };
  // Un trait qui passe sur un repère prêterait à confusion : très pénalisé.
  const crossing = (start: Point, end: Point) => CROSSED_MARK_COST * input.obstacles.filter((o) => segmentNear(start, end, o, o.r * 0.7)).length;

  /** Toutes les places autour d'un virage, même de biais, dont le trait ne coupe pas la piste : les plus proches d'abord. */
  const placesAround = (label: LabelRequest): Place[] => {
    const hw = label.width / 2;
    const hh = (label.height ?? LABEL_HEIGHT) / 2;
    const list: Place[] = [];
    for (const { dx, dy } of SEARCH_OFFSETS) {
      const rect = { x: label.anchor.x + dx, y: label.anchor.y + dy, hw, hh };
      const reach = rectPointDistance(rect, label.anchor);
      const room = Math.min(...input.obstacles.map((o) => rectPointDistance(rect, o) - o.r));
      if (reach < firstReach || room < GAP - SQUEEZE || !inBounds(rect) || onTrack(rect)) continue;
      const ux = (Math.max(rect.x - hw, Math.min(label.anchor.x, rect.x + hw)) - label.anchor.x) / reach;
      const uy = (Math.max(rect.y - hh, Math.min(label.anchor.y, rect.y + hh)) - label.anchor.y) / reach;
      const [start, end] = leaderEnds(label.anchor, rect, { x: ux, y: uy }, input.trackHalfWidth);
      if (!cutsTrack(start, end)) list.push({ rect, ux, uy, room, cost: reach + crossing(start, end) });
    }
    return list.sort((a, b) => a.cost - b.cost);
  };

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
        if (!inBounds(rect) || onTrack(rect) || input.obstacles.some((o) => rectPointDistance(rect, o) < o.r + GAP)) continue;
        // Le plus près possible ; l'extérieur du virage l'emporte à distance presque égale.
        const out = label.outside ? ux * label.outside.x + uy * label.outside.y : 0;
        const [start, end] = leaderEnds(label.anchor, rect, { x: ux, y: uy }, input.trackHalfWidth);
        list.push({ rect, cost: d - 12 * out + crossing(start, end), ux, uy, acrossTrack: cutsTrack(start, end) });
        break; // plus loin dans cette direction ne ferait que rallonger le trait
      }
    }
    return list.sort((a, b) => a.cost - b.cost);
  };

  /** La place libre la plus proche, aussi loin qu'il le faut. */
  const farthestFree = (label: LabelRequest, isApart: (spot: Spot) => boolean): Spot | null => {
    const hw = label.width / 2;
    const hh = (label.height ?? LABEL_HEIGHT) / 2;
    let best: (Spot & { d: number }) | null = null;
    for (let k = 0; k < 64; k++) {
      const angle = (k / 64) * 2 * Math.PI;
      const ux = Math.cos(angle);
      const uy = Math.sin(angle);
      for (let d = clearTrack; d < (best?.d ?? 1000); d += 4) {
        const spot = { rect: { x: label.anchor.x + ux * d, y: label.anchor.y + uy * d, hw, hh }, ux, uy };
        if (!inBounds(spot.rect)) break;
        if (onTrack(spot.rect) || input.obstacles.some((o) => rectPointDistance(spot.rect, o) < o.r + GAP) || !isApart(spot)) continue;
        best = { ...spot, d };
        break;
      }
    }
    return best;
  };

  const options = input.labels.map((label) => {
    let places: Place[] | undefined; // calculées une seule fois, et seulement si les candidats ne suffisent pas
    return { label, candidates: candidatesOf(label), places: () => (places ??= placesAround(label)) };
  });
  const clear = ({ candidates }: { candidates: readonly Candidate[] }) => candidates.filter((c) => !c.acrossTrack).length;
  const order = [...options].sort((a, b) => clear(a) - clear(b));
  const placed = new Map<string, Spot & { link: [Point, Point] }>();
  for (const { label, candidates, places } of order) {
    const taken = [...placed.values()];
    const linkOf = ({ rect, ux, uy }: Spot) => leaderEnds(label.anchor, rect, { x: ux, y: uy }, input.trackHalfWidth);
    const isApart = ({ rect }: Spot) => !taken.some((t) => rectsOverlap(rect, t.rect, GAP));
    // Un trait ne passe pas sur un libellé : ni celui de cette place sur les autres, ni les leurs sur elle.
    const isReadable = (spot: Spot) => isApart(spot) && !taken.some((t) => segmentCrosses(...linkOf(spot), t.rect) || segmentCrosses(...t.link, spot.rect));
    const nearest = (isFree: (spot: Spot) => boolean) => candidates.find((c) => !c.acrossTrack && isFree(c)) ?? places().find((c) => c.room >= GAP && isFree(c)) ?? places().find(isFree);
    // Plus de place libre près du virage : on s'éloigne (au-delà de la portée habituelle) plutôt que de recouvrir.
    const spot = nearest(isReadable) ?? nearest(isApart) ?? candidates.find(isApart) ?? farthestFree(label, isApart);
    if (spot) placed.set(label.id, { ...spot, link: linkOf(spot) });
  }

  return input.labels.flatMap((label) => {
    const p = placed.get(label.id);
    if (!p) return [];
    const { rect, link } = p;
    const [start, end] = link;
    const len = Math.hypot(end.x - start.x, end.y - start.y);
    const leader = len > 4 ? { x1: start.x, y1: start.y, x2: end.x - ((end.x - start.x) / len) * 2, y2: end.y - ((end.y - start.y) / len) * 2 } : null;
    return [{ id: label.id, x: rect.x, y: rect.y, width: rect.hw * 2, height: rect.hh * 2, leader, cutsTrack: leader !== null && cutsTrack(start, end) }];
  });
}

/** Ce qui se recouvre encore (pour les tests) : libellé sur piste, sur repère, sur libellé, trait sur un libellé, repères trop proches. */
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
  labels.forEach(({ id, leader }) => {
    const struck = leader && rects.find((one) => one.id !== id && segmentCrosses({ x: leader.x1, y: leader.y1 }, { x: leader.x2, y: leader.y2 }, one.rect));
    if (struck) problems.push(`trait de ${id} sur ${struck.id}`);
  });
  marks.forEach((a, i) =>
    marks.slice(i + 1).forEach((b, j) => {
      if (Math.hypot(a.x - b.x, a.y - b.y) < MARK_SPACING - 0.5) problems.push(`repères ${i} et ${i + j + 1} trop proches`);
    }),
  );
  return problems;
}
