// Carte du circuit : le tracé reconstitué (circuit.json) et la place de chaque voiture à un instant.
// Le nord est en haut, comme sur une carte ; ma voiture est la plus visible.
import { useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from 'react';
import type { MarkTone, Tone } from '@/design/tones';
import { cornerNumber } from '@/lib/corners';
import { formatWindTo } from '@/lib/format';
import { BADGE_GAP, CORNER_BADGE_RADIUS, LABEL_PAD, labelWidth, placeLabels, spreadMarks } from '@/lib/labelLayout';
import { mapPointAt } from '@/lib/race';
import { windField } from '@/lib/wind';
import styles from './TrackMap.module.css';

const ARROW_HEAD = 0.035; // demi-longueur de la flèche du sens, en part de la taille du circuit
const MARK_RADIUS = 7; // un repère, avec son liseré
const SELECTED_RADIUS = 10; // l'anneau du repère ouvert, toujours le même
const SIDE_MARGINS = [84, 72, 60, 48, 36, 24]; // place des écarts des virages de chaque côté du tracé, la plus large d'abord
const MIN_PLOT_PX = 120; // place laissée au tracé quand la carte est trop étroite pour ses bulles

export interface TrackMapCar {
  id: string;
  /** Avancement sur le tour, de 0 (ligne de départ) à 1. */
  progress: number;
  me?: boolean;
  /** Nom lu par les lecteurs d'écran et affiché au survol. */
  name?: string;
}

/** Un virage posé sur la carte : sa pastille à l'apex, et une bulle avec sa valeur, signée et colorée. */
export interface TrackMapCorner {
  id: string;
  /** Avancement de l'apex sur le tour, de 0 à 1. */
  progress: number;
  /** La valeur de la bulle, déjà écrite (« +0,38 s ») ; sans elle, le numéro seul situe le virage. */
  value?: string;
  /** Vert : plus rapide ; rouge : plus lent ; neutre : pareil. */
  tone: Tone;
  /** Phrase complète, au survol et pour les lecteurs d'écran. */
  description: string;
  /**
   * L'étendue du virage sur le tour (avancement de début et de fin) : le tronçon de piste est alors
   * dessiné en zone, sous la pastille.
   */
  span?: readonly [number, number];
  /** Le virage choisi : sa zone et sa bulle ressortent. */
  selected?: boolean;
  /** Rend la zone, la pastille et la bulle cliquables (un clic montre le détail du virage). */
  onSelect?: () => void;
}

/** Un repère posé à l'endroit précis où quelque chose s'est passé : un dépassement, une erreur. */
export interface TrackMapMark {
  id: string;
  /** Position sur le circuit, en mètres : x vers l'est, y vers le nord (comme les points du tracé). */
  x: number;
  y: number;
  /** Mêmes formes que la frise « Mes moments » : triangle haut = je dépasse, bas = je suis dépassé. */
  shape: 'up' | 'down' | 'diamond';
  tone: MarkTone;
  /** Phrase complète, au survol et pour les lecteurs d'écran (« Je dépasse Keller, tour 6 »). */
  description: string;
  /** Le repère dont la vidéo est ouverte : cerclé de clair. */
  selected?: boolean;
  /** Rend le repère cliquable (ouvre la vidéo du moment). */
  onSelect?: () => void;
}

/** Ce qui décide de la place d'un libellé de virage. */
type CornerPlacement = Pick<TrackMapCorner, 'id' | 'progress'> & { value?: string };

export interface TrackMapProps {
  /** Points du tracé : [avancement, x vers l'est, y vers le nord] en mètres. */
  points: readonly (readonly number[])[];
  cars?: readonly TrackMapCar[];
  /** Virages à montrer sur le tracé (carte des virages). */
  corners?: readonly TrackMapCorner[];
  /** Le tronçon de piste de chaque virage prend la couleur de son écart (temps gagné ou perdu). */
  colorZones?: boolean;
  /** Repères d'événements, au mètre près, par-dessus les virages. */
  marks?: readonly TrackMapMark[];
  /** Début de chaque secteur, en avancement sur le tour : la piste alterne deux teintes, S1, S2… à côté. */
  sectors?: readonly number[];
  /** Description pour les lecteurs d'écran (« Carte du circuit, ma voiture en P3 »). */
  label: string;
  /**
   * `large` : la carte occupe une carte de la page à elle seule (La semaine), plus haute que la carte d'appoint ;
   * `overlay` : posée sur une vidéo, elle suit la taille de l'image.
   */
  size?: 'default' | 'large' | 'overlay';
  /** D'où vient le vent, en degrés depuis le nord : des flèches traversent la carte dans le sens où il souffle. */
  windFromDeg?: number;
}

// Des listes vides toujours les mêmes : le tracé ne se recalcule pas à chaque rendu.
const NO_CARS: readonly TrackMapCar[] = [];
const NO_CORNERS: readonly TrackMapCorner[] = [];
const NO_MARKS: readonly TrackMapMark[] = [];
const NO_SECTORS: readonly number[] = [];

/** Un élément de la carte qui se clique, comme un bouton. */
const pressable = (onSelect: () => void) => ({
  role: 'button',
  tabIndex: 0,
  onClick: onSelect,
  // La souris n'y laisse pas le focus : sur une vidéo, l'espace met ensuite en pause au lieu de recliquer.
  onMouseDown: (event: MouseEvent) => event.preventDefault(),
  onKeyDown: (event: KeyboardEvent) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    onSelect();
  },
});

/**
 * Le sens de la course : une flèche à côté de la piste, juste après la ligne de départ, du côté extérieur.
 * Si un repère la couvre là, elle avance le long de la piste ou change de côté ; sans place libre, la plus dégagée.
 * `clearance` : la place libre autour d'un point de la carte, négative quand un repère le couvre.
 */
function directionArrow(points: TrackMapProps['points'], size: number, center: { x: number; y: number }, clearance: (at: { x: number; y: number }) => number) {
  const head = size * ARROW_HEAD;
  const away = size * 0.06;
  const spots = [0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08].flatMap((progress) => {
    const f = mapPointAt(points, progress) ?? { x: 0, y: 0 };
    const g = mapPointAt(points, progress + 0.006) ?? { x: 1, y: 0 };
    const length = Math.hypot(g.x - f.x, g.y - f.y) || 1;
    const ux = (g.x - f.x) / length;
    const uy = -(g.y - f.y) / length;
    const outward = -uy * (f.x - center.x) + ux * (-f.y - center.y) >= 0 ? 1 : -1;
    return [outward, -outward].map((side) => ({ x: f.x - uy * side * away, y: -f.y + ux * side * away, ux, uy }));
  });
  const [first = { x: 0, y: 0, ux: 1, uy: 0 }, ...others] = spots;
  // L'autre côté de la piste peut tomber sur un autre morceau du tracé : jamais dessus.
  const offTrack = others.filter((spot) => points.every((p) => Math.hypot((p[1] ?? 0) - spot.x, -(p[2] ?? 0) - spot.y) > away * 0.8));
  const candidates = [first, ...offTrack];
  const { x, y, ux, uy } = candidates.find((spot) => clearance(spot) >= 0) ?? candidates.reduce((a, b) => (clearance(b) > clearance(a) ? b : a));
  const at = (along: number, across: number) => `${(x + ux * head * along - uy * head * across).toFixed(1)} ${(y + uy * head * along + ux * head * across).toFixed(1)}`;
  return { x, y, path: `M${at(-1, 0)}L${at(1, 0)}M${at(0.2, 0.7)}L${at(1, 0)}L${at(0.2, -0.7)}` };
}

export function TrackMap({ points, cars = NO_CARS, corners = NO_CORNERS, colorZones = false, marks = NO_MARKS, sectors = NO_SECTORS, label, size = 'default', windFromDeg }: TrackMapProps) {
  const gradientId = useId();
  // Mètres de carte par pixel d'écran, mesurés : les textes (secteurs, virages) gardent la taille de
  // texte de l'appli quelle que soit la taille du circuit ou de la carte.
  const svgRef = useRef<SVGSVGElement>(null);
  // Largeur de la carte à l'écran et sa hauteur maximale (CSS) : elles ne dépendent pas de la vue,
  // donc la mesure ne boucle jamais.
  const [box, setBox] = useState<{ width: number; maxHeight: number } | null>(null);
  // Marge des noms de secteur, en part de la taille du circuit ; au plus juste quand la carte cache la vidéo.
  const sectorMargin = size === 'overlay' ? 0.05 : 0.1;
  // Le placement est long à calculer (dizaines de repères) : il n'est refait que si une position change, pas
  // quand un virage ou un repère est choisi.
  const cornerPlaces = JSON.stringify(corners.map(({ id, progress, value }): CornerPlacement => ({ id, progress, ...(value === undefined ? {} : { value }) })));
  const markPlaces = JSON.stringify(marks.map(({ x, y }) => ({ x, y })));
  const frame = useMemo(() => {
    const corners = JSON.parse(cornerPlaces) as CornerPlacement[];
    const marks = JSON.parse(markPlaces) as { x: number; y: number }[];
    const xs = points.map((p) => p[1] ?? 0);
    const ys = points.map((p) => -(p[2] ?? 0)); // y vers le nord : vers le haut de l'écran
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const size = Math.max(maxX - minX, maxY - minY, 1);
    const pad = size * 0.06;
    const path = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${(p[1] ?? 0).toFixed(1)} ${(-(p[2] ?? 0)).toFixed(1)}`).join('') + 'Z';
    // La ligne de départ : un petit trait en travers de la piste, au point d'avancement 0.
    const a = mapPointAt(points, 0) ?? { x: 0, y: 0 };
    const b = mapPointAt(points, 0.004) ?? { x: 1, y: 0 };
    const dx = b.x - a.x;
    const dy = -(b.y - a.y);
    const norm = Math.hypot(dx, dy) || 1;
    const half = size * 0.025;
    const start = { x1: a.x - (dy / norm) * half, y1: -a.y + (dx / norm) * half, x2: a.x + (dy / norm) * half, y2: -a.y - (dx / norm) * half };
    // Secteurs : un morceau de tracé par secteur, et son nom posé à l'extérieur, au milieu du secteur.
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const bounds = sectors.length > 1 ? [...sectors, 1] : [];
    const parts = bounds.slice(0, -1).map((from, i) => {
      const to = bounds[i + 1] ?? 1;
      const steps = Math.max(2, Math.ceil((to - from) * 300));
      const pts = Array.from({ length: steps + 1 }, (_, k) => mapPointAt(points, Math.min(0.99999, from + ((to - from) * k) / steps)));
      const d = pts
        .filter((p): p is { x: number; y: number } => p !== null)
        .map((p, k) => `${k === 0 ? 'M' : 'L'}${p.x.toFixed(1)} ${(-p.y).toFixed(1)}`)
        .join('');
      const mid = mapPointAt(points, (from + to) / 2) ?? { x: cx, y: -cy };
      const vx = mid.x - cx;
      const vy = -mid.y - cy;
      const len = Math.hypot(vx, vy) || 1;
      const out = size * 0.07;
      return { d, label: `S${i + 1}`, x: mid.x + (vx / len) * out, y: -mid.y + (vy / len) * out };
    });
    // Une unité de texte (px de l'appli) en mètres de la carte. Avec les bulles des virages, la marge
    // en dépend elle-même (84 × 46 unités de chaque côté, moins pour des numéros seuls) : l'échelle se calcule d'un coup, sans
    // mesurer la vue qu'elle produit. W0 + 2·84·m = m·largeur, donc m = W0 / (largeur − 168), et de
    // même en hauteur quand la carte atteint sa hauteur maximale.
    const withValues = corners.some((c) => c.value !== undefined);
    const labelY = withValues ? 46 : 28;
    const fixed = parts.length > 0 ? size * sectorMargin : 0; // marge des noms de secteur, fixe
    const solve = (span: number, pixels: number, margin: number) => span / Math.max(pixels - 2 * margin, MIN_PLOT_PX);
    const layoutWith = (labelX: number) => {
      const textScale = box
        ? corners.length > 0 && parts.length === 0
          ? Math.max(solve(maxX - minX + 2 * pad, box.width, labelX), solve(maxY - minY + 2 * pad, box.maxHeight, labelY))
          : Math.max((maxX - minX + 2 * (pad + fixed)) / box.width, (maxY - minY + 2 * (pad + fixed)) / box.maxHeight)
        : size * 0.0035;
      // Marge pour les noms de secteur, ou pour les bulles des virages (plus larges que hautes).
      const extraX = parts.length > 0 ? fixed : corners.length > 0 ? textScale * labelX : 0;
      const extraY = parts.length > 0 ? fixed : corners.length > 0 ? textScale * labelY : 0;
      // Ce qui est posé sur la piste, en pixels de l'appli (le tracé est en mètres) : les repères
      // cliquables d'abord, écartés s'ils tombent au même endroit ; puis les libellés des virages,
      // posés là où ils ne recouvrent ni la piste, ni un repère, ni un autre libellé.
      const toPx = (v: number) => v / textScale;
      const trackPx = points.map((pt) => ({ x: toPx(pt[1] ?? 0), y: toPx(-(pt[2] ?? 0)) }));
      const trackHalfWidth = toPx(size * 0.035) / 2;
      const spread = spreadMarks(
        marks.map((m) => ({ x: toPx(m.x), y: toPx(-m.y) })),
        { track: trackPx, trackHalfWidth },
      );
      const headPx = toPx(size * ARROW_HEAD);
      const direction = directionArrow(points, size, { x: (minX + maxX) / 2, y: (minY + maxY) / 2 }, ({ x, y }) =>
        Math.min(...spread.map((m) => Math.hypot(m.x - toPx(x), m.y - toPx(y)) - MARK_RADIUS - headPx)),
      );
      const arrowPx = { x: toPx(direction.x), y: toPx(direction.y), r: headPx + 4 };
      const startPx = { x: toPx(a.x), y: toPx(-a.y), r: toPx(half) + 2 };
      const labels = placeLabels({
        track: trackPx,
        trackHalfWidth,
        obstacles: [...spread.map((m) => ({ x: m.x, y: m.y, r: m.hitRadius })), arrowPx, startPx],
        bounds: {
          minX: toPx(minX - pad - extraX),
          minY: toPx(minY - pad - extraY),
          maxX: toPx(maxX + pad + extraX),
          maxY: toPx(maxY + pad + extraY),
        },
        labels: corners.flatMap((corner) => {
          const apex = mapPointAt(points, corner.progress);
          if (!apex) return [];
          // L'extérieur du virage : à l'opposé de là où la piste tourne.
          const before = mapPointAt(points, (corner.progress + 0.985) % 1);
          const after = mapPointAt(points, (corner.progress + 0.015) % 1);
          let outside: { x: number; y: number } | null = null;
          if (before && after) {
            const ix = (before.x + after.x) / 2 - apex.x;
            const iy = -(before.y + after.y) / 2 + apex.y;
            const len = Math.hypot(ix, iy);
            if (len > Math.hypot(after.x - before.x, after.y - before.y) * 0.04) outside = { x: -ix / len, y: -iy / len };
          }
          return [{ id: corner.id, anchor: { x: toPx(apex.x), y: toPx(-apex.y) }, outside, width: labelWidth(corner.value) }];
        }),
      });
      return { textScale, extraX, extraY, spread, direction, labels };
    };
    // Une piste repliée sur elle-même, ou trop de repères, et un numéro ne trouve plus de place sans que son trait
    // coupe la piste : la marge des côtés se réduit alors juste assez, et le tracé, plus grand, lui en laisse.
    const attempts = (withValues ? SIDE_MARGINS : [28]).values();
    let layout = layoutWith(attempts.next().value ?? 28);
    const cuts = ({ labels }: typeof layout) => labels.filter((l) => l.cutsTrack).length;
    for (const margin of attempts) {
      if (!box || cuts(layout) === 0) break; // avant la première mesure, rien n'est encore montré
      const larger = layoutWith(margin);
      if (larger.labels.length >= layout.labels.length && cuts(larger) < cuts(layout)) layout = larger;
    }
    const { textScale, extraX, extraY, spread, direction, labels } = layout;
    const width = maxX - minX + 2 * (pad + extraX);
    const height = maxY - minY + 2 * (pad + extraY);
    return {
      viewBox: `${minX - pad - extraX} ${minY - pad - extraY} ${width} ${height}`,
      ratio: width / height,
      size,
      path,
      start,
      arrow: direction.path,
      parts,
      labels,
      spread,
      textScale,
      // Ce que les flèches du vent contournent : la flèche du sens de la course et les noms de secteur.
      windObstacles: [
        { x: direction.x, y: direction.y, r: size * ARROW_HEAD + 4 * textScale },
        ...parts.map((part) => ({ x: part.x, y: part.y, r: 12 * textScale, tipOnly: true })),
      ],
    };
  }, [points, sectors, cornerPlaces, markPlaces, box, sectorMargin]);

  const byId = new Map(corners.map((c) => [c.id, c]));
  const cornerLabels = frame.labels.flatMap((l) => {
    const corner = byId.get(l.id);
    return corner ? [{ ...l, corner }] : [];
  });
  // Zones des virages : le tronçon de piste de chaque virage qui a une étendue.
  const zones = corners.flatMap((corner, rank) => {
    if (!corner.span) return [];
    const [from, to] = corner.span;
    const end = to >= from ? to : to + 1;
    const steps = Math.max(2, Math.ceil((end - from) * 300));
    const d = Array.from({ length: steps + 1 }, (_, k) => mapPointAt(points, (from + ((end - from) * k) / steps) % 1))
      .filter((p): p is { x: number; y: number } => p !== null)
      .map((p, k) => `${k === 0 ? 'M' : 'L'}${p.x.toFixed(1)} ${(-p.y).toFixed(1)}`)
      .join('');
    return [{ id: corner.id, d, alt: rank % 2 === 1, tone: colorZones ? corner.tone : undefined, selected: corner.selected ?? false, onSelect: corner.onSelect, description: corner.description }];
  });
  const placedMarks = frame.spread.flatMap((place, i) => {
    const mark = marks[i];
    return mark ? [{ ...mark, ...place }] : [];
  });

  const wind = useMemo(() => (windFromDeg === undefined ? null : windField(points, windFromDeg, frame.textScale, frame.windObstacles)), [points, windFromDeg, frame.textScale, frame.windObstacles]);

  useLayoutEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const measure = () => {
      const width = Math.round(svg.getBoundingClientRect().width);
      if (width <= 0) return;
      const maxHeight = Number.parseFloat(getComputedStyle(svg).maxHeight) || Number.POSITIVE_INFINITY;
      setBox((previous) => (previous?.width === width && previous.maxHeight === maxHeight ? previous : { width, maxHeight }));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(svg);
    return () => observer.disconnect();
  }, []);

  // Les autres d'abord, ma voiture en dernier : dans un SVG le dernier dessiné est au-dessus, et mon
  // point orange ne doit jamais être caché par une autre voiture.
  const ordered = [...cars].sort((a, b) => Number(a.me ?? false) - Number(b.me ?? false));
  const r = frame.size * 0.014;
  return (
    <svg ref={svgRef} className={styles.map} data-size={size} data-corners={corners.length > 0} style={{ '--ratio': frame.ratio } as CSSProperties} viewBox={frame.viewBox} role="img" aria-label={label}>
      {wind && windFromDeg !== undefined && (
        // Le vent passe sous la piste : on voit sur chaque ligne droite s'il est de face ou de dos.
        <g className={styles.wind}>
          <title>{`Vent ${formatWindTo(windFromDeg)}`}</title>
          {wind.streams.map(({ across, tail, tip }, i) => {
            const px = frame.textScale;
            return (
              <g key={across} transform={`matrix(${wind.ux} ${wind.uy} ${-wind.uy} ${wind.ux} ${-wind.uy * across} ${wind.ux * across})`}>
                <linearGradient id={`${gradientId}${i}`} gradientUnits="userSpaceOnUse" x1={tail} x2={tip} y1="0" y2="0">
                  <stop offset="0" stopColor="currentColor" stopOpacity="0.05" />
                  <stop offset="1" stopColor="currentColor" />
                </linearGradient>
                <path d={`M${tail} 0L${tip - 8 * px} ${-1.5 * px}V${1.5 * px}Z`} fill={`url(#${gradientId}${i})`} />
                <path d={`M${tip} 0L${tip - 12 * px} ${-5.5 * px}L${tip - 9 * px} 0L${tip - 12 * px} ${5.5 * px}Z`} fill="currentColor" />
              </g>
            );
          })}
        </g>
      )}
      {wind && <path className={styles.halo} d={frame.path} strokeWidth={frame.size * 0.035 + 8 * frame.textScale} />}
      <path className={styles.asphalt} d={frame.path} strokeWidth={frame.size * 0.035} />
      {frame.parts.map((part, i) => (
        <path key={part.label} className={styles.sector} data-alt={i % 2 === 1} d={part.d} strokeWidth={frame.size * 0.035} />
      ))}
      {frame.parts.map((part) => (
        // Le tracé est en mètres : le nom du secteur garde la taille de texte de l'appli, mise à l'échelle de la carte.
        <g key={part.label} transform={`translate(${part.x.toFixed(1)} ${part.y.toFixed(1)}) scale(${frame.textScale.toFixed(3)})`}>
          <text className={styles.sectorLabel}>{part.label}</text>
        </g>
      ))}
      {zones.map((zone) => (
        <path
          key={zone.id}
          className={styles.zone}
          data-selected={zone.selected}
          data-alt={zone.alt}
          data-tone={zone.tone}
          data-clickable={zone.onSelect !== undefined}
          d={zone.d}
          strokeWidth={frame.size * 0.035}
          onClick={zone.onSelect}
        >
          <title>{zone.description}</title>
        </path>
      ))}
      <line className={styles.startLine} {...frame.start} strokeWidth={frame.size * 0.008} />
      {wind && <path className={styles.halo} d={frame.arrow} strokeWidth={frame.size * 0.007 + 8 * frame.textScale} />}
      <path className={styles.direction} d={frame.arrow} strokeWidth={frame.size * 0.007}>
        <title>Sens de la course</title>
      </path>
      {/* Libellés et repères en pixels de l'appli : mêmes tailles quelle que soit la taille du circuit. */}
      <g transform={`scale(${frame.textScale.toFixed(4)})`}>
        {cornerLabels.map(({ corner, x, y, width, height, leader }) => (
          // Le libellé du virage, à côté de la piste, relié au virage par un trait : le numéro dans un cercle
          // (demande de Quentin du 22/12 : il ne se confond pas avec l'écart), puis l'écart.
          <g
            key={corner.id}
            className={styles.corner}
            data-tone={corner.tone}
            data-selected={corner.selected ?? false}
            data-clickable={corner.onSelect !== undefined}
            {...(corner.onSelect
              ? {
                  ...pressable(corner.onSelect),
                  'aria-pressed': corner.selected ?? false,
                  'aria-label': corner.description,
                }
              : {})}
          >
            <title>{corner.description}</title>
            {leader && <line className={styles.cornerLink} {...leader} />}
            {/* Cible du clic, invisible, juste la taille du texte. */}
            <rect className={styles.cornerHit} x={x - width / 2} y={y - height / 2} width={width} height={height} />
            <circle className={styles.cornerBadge} cx={x - width / 2 + LABEL_PAD + CORNER_BADGE_RADIUS} cy={y} r={CORNER_BADGE_RADIUS - 1} />
            <text className={styles.cornerId} x={x - width / 2 + LABEL_PAD + CORNER_BADGE_RADIUS} y={y}>
              {cornerNumber(corner.id)}
            </text>
            {corner.value !== undefined && (
              <text className={styles.cornerValue} x={x - width / 2 + LABEL_PAD + 2 * CORNER_BADGE_RADIUS + BADGE_GAP} y={y}>
                {corner.value}
              </text>
            )}
            {corner.selected && <line className={styles.cornerUnderline} x1={x - width / 2 + LABEL_PAD} x2={x + width / 2 - LABEL_PAD} y1={y + height / 2 + 2} y2={y + height / 2 + 2} />}
          </g>
        ))}
        {/* Les repères en dernier : rien ne passe jamais devant eux ; celui dont la vidéo est ouverte par-dessus les autres. */}
        {[...placedMarks].sort((a, b) => Number(a.selected ?? false) - Number(b.selected ?? false)).map((mark) => {
          const r = 6;
          const shape =
            mark.shape === 'up'
              ? `M0 ${-r}L${r} ${r * 0.8}L${-r} ${r * 0.8}Z`
              : mark.shape === 'down'
                ? `M${-r} ${-r * 0.8}L${r} ${-r * 0.8}L0 ${r}Z`
                : `M0 ${-r - 1}L${r + 1} 0L0 ${r + 1}L${-r - 1} 0Z`;
          return (
            <g
              key={mark.id}
              className={styles.mark}
              data-tone={mark.tone}
              data-clickable={mark.onSelect !== undefined}
              data-selected={mark.selected ?? false}
              transform={`translate(${mark.x.toFixed(1)} ${mark.y.toFixed(1)})`}
              {...(mark.onSelect
                ? {
                    ...pressable(mark.onSelect),
                    'aria-label': `${mark.description} : voir la vidéo`,
                    'aria-pressed': mark.selected,
                  }
                : {})}
            >
              <title>{mark.description}</title>
              {/* Une cible plus large que le repère, plus petite quand un autre est tout près. */}
              <circle className={styles.markHit} r={mark.hitRadius} />
              {mark.selected && <circle className={styles.markRing} r={SELECTED_RADIUS} />}
              <path className={styles.markShape} d={shape} />
            </g>
          );
        })}
      </g>
      {ordered.map((car) => {
        const p = mapPointAt(points, car.progress);
        if (!p) return null;
        return car.me ? (
          <circle key={car.id} className={styles.me} cx={p.x} cy={-p.y} r={r * 1.3} strokeWidth={r * 0.45}>
            {car.name && <title>{car.name}</title>}
          </circle>
        ) : (
          <circle key={car.id} className={styles.other} cx={p.x} cy={-p.y} r={r} strokeWidth={r * 0.45}>
            {car.name && <title>{car.name}</title>}
          </circle>
        );
      })}
    </svg>
  );
}
