// Le vent dessiné sur la carte du circuit : des flèches parallèles qui traversent le tracé. Géométrie
// seule, en unités de la carte (mètres, y vers le bas) ; le dessin est dans TrackMap.

/** Une flèche dans le repère du vent : `along` dans le sens où il souffle, `across` perpendiculaire. */
export interface WindStream {
  across: number;
  tail: number;
  tip: number;
}

export interface WindField {
  /** Direction où va le vent, en vecteur unité (x vers la droite, y vers le bas). */
  ux: number;
  uy: number;
  streams: WindStream[];
}

/** Ce qu'une flèche évite (un nom de secteur, la flèche du sens de la course) : un disque, en unités de la carte. */
export interface WindObstacle {
  x: number;
  y: number;
  r: number;
  /** Seule la pointe l'évite (un nom de secteur, que son liseré détache déjà du corps de la flèche). */
  tipOnly?: boolean;
}

/** Largeur que prend une flèche, en pixels de l'appli : une petite carte (posée sur la vidéo) en a moins, pour respirer. */
const STREAM_ROOM = 46;
const MIN_STREAMS = 3;
const MAX_STREAMS = 5;
/** Part de l'écart entre deux flèches dont chacune peut se décaler, de chaque côté, pour éviter un obstacle. */
const MAX_SHIFT = 0.48;
// La pointe et le corps de la flèche, en pixels de l'appli.
const HEAD = 12;
const HALF_HEAD = 5.5;
const HALF_STEM = 2;

/**
 * Des flèches réparties sur toute la largeur du circuit vu face au vent. Chacune part juste avant la piste
 * et finit juste après : sa pointe n'est jamais cachée par le tracé.
 *
 * @param points tracé : [avancement, x vers l'est, y vers le nord]
 * @param fromDeg d'où vient le vent, en degrés depuis le nord, sens horaire
 * Une flèche qui toucherait un obstacle se décale juste assez pour passer à côté.
 *
 * @param unit un pixel de l'appli, en unités de la carte
 */
export function windField(points: readonly (readonly number[])[], fromDeg: number, unit: number, obstacles: readonly WindObstacle[] = []): WindField {
  const angle = ((fromDeg + 180) * Math.PI) / 180;
  const ux = Math.sin(angle);
  const uy = -Math.cos(angle);
  if (points.length === 0) return { ux, uy, streams: [] };
  const projected = points.map((p) => {
    const x = p[1] ?? 0;
    const y = -(p[2] ?? 0);
    return { along: x * ux + y * uy, across: -x * uy + y * ux };
  });
  const low = Math.min(...projected.map((p) => p.across));
  const high = Math.max(...projected.map((p) => p.across));
  const count = Math.min(MAX_STREAMS, Math.max(MIN_STREAMS, Math.floor((high - low) / (STREAM_ROOM * unit))));
  const gap = (high - low) / count;
  const blocked = obstacles.map((o) => ({ along: o.x * ux + o.y * uy, across: -o.x * uy + o.y * ux, r: o.r, tipOnly: o.tipOnly ?? false }));
  /** La flèche à cette largeur, et de combien elle entre dans l'obstacle le plus gênant (0 : elle passe à côté de tous). */
  const streamAt = (across: number): { stream: WindStream; overlap: number } | null => {
    // La piste que cette flèche croise, à la largeur de sa pointe et du tracé près.
    const near = projected.filter((p) => Math.abs(p.across - across) < 16 * unit).map((p) => p.along);
    if (near.length === 0) return null;
    const tail = Math.min(...near) - 26 * unit;
    const tip = Math.max(...near) + 34 * unit;
    let overlap = 0;
    for (const o of blocked) {
      // Seule la partie bien visible compte : le début de la flèche est presque effacé.
      const from = o.tipOnly ? tip - 40 * unit : tail + 0.4 * (tip - tail);
      const half = o.along + o.r > tip - HEAD * unit ? HALF_HEAD : HALF_STEM;
      const distance = Math.hypot(o.across - across, Math.max(from - o.along, o.along - tip, 0));
      overlap = Math.max(overlap, o.r + half * unit - distance);
    }
    return { stream: { across, tail, tip }, overlap };
  };
  const steps = 16;
  const shifts = [0, ...Array.from({ length: steps }, (_, k) => ((k + 1) / steps) * MAX_SHIFT * gap).flatMap((d) => [d, -d])];
  const streams = Array.from({ length: count }, (_, i) => low + gap * (i + 0.5)).flatMap((center) => {
    let best: { stream: WindStream; overlap: number } | null = null;
    for (const shift of shifts) {
      const candidate = streamAt(center + shift);
      if (candidate && (best === null || candidate.overlap < best.overlap)) best = candidate;
      if (best?.overlap === 0) break;
    }
    return best ? [best.stream] : [];
  });
  return { ux, uy, streams };
}
