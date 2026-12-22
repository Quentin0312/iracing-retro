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

/**
 * Des flèches réparties sur toute la largeur du circuit vu face au vent. Chacune part juste avant la piste
 * et finit juste après : sa pointe n'est jamais cachée par le tracé.
 *
 * @param points tracé : [avancement, x vers l'est, y vers le nord]
 * @param fromDeg d'où vient le vent, en degrés depuis le nord, sens horaire
 * @param unit un pixel de l'appli, en unités de la carte
 */
export function windField(points: readonly (readonly number[])[], fromDeg: number, unit: number, count = 5): WindField {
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
  const gap = (high - low) / count;
  const streams = Array.from({ length: count }, (_, i) => low + gap * (i + 0.5)).flatMap((across) => {
    // La piste que cette flèche croise, à la largeur de sa pointe et du tracé près.
    const near = projected.filter((p) => Math.abs(p.across - across) < 16 * unit).map((p) => p.along);
    return near.length > 0 ? [{ across, tail: Math.min(...near) - 26 * unit, tip: Math.max(...near) + 34 * unit }] : [];
  });
  return { ux, uy, streams };
}
