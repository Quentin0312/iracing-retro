// Le composant graphique de l'appli : le seul. Tout graphique en courbe passe par lui, pour que
// les règles de la spec soient appliquées d'office, sans que chaque page ait à y penser :
//   - titre court, axes gradués avec leur unité, légende dès qu'il y a deux séries ;
//   - quadrillage léger sur les deux axes, graduations rondes, repères de temps selon la période ;
//   - chaque point est dessiné (on voit combien de données il y a), valeur au survol et au clavier ;
//   - axe jamais inversé : le plus petit est en bas, aucune option ne le retourne ;
//   - un seul axe vertical (jamais deux échelles sur le même graphique).
import { Fragment, useId, useMemo, useState, type KeyboardEvent, type PointerEvent, type ReactElement, type ReactNode } from 'react';
import type { SeriesTone, Tone } from '@/design/tones';
import { SERIES_TONES } from '@/design/tones';
import { formatDate } from '@/lib/format';
import { gapArea } from '@/lib/gapArea';
import { filterByPeriod, type Period } from '@/lib/period';
import { placePointLabels, type Segment } from '@/lib/pointLabels';
import { linearAxis, nearest, position, timeAxis, type Axis } from '@/lib/scales';
import { useElementWidth } from '@/lib/useElementWidth';
import { iconShape, type IconName } from './Icon';
import { InfoTip } from './InfoTip';
import { labelSizes, lineWidth, PointLabel } from './PointLabel';
import styles from './Chart.module.css';

export interface ChartPoint {
  /** Abscisse : une date en millisecondes (axe du temps) ou un nombre (tour, virage…). */
  x: number;
  y: number;
  /**
   * Hors échelle (un tour avec arrêt au stand) : le point ne compte pas dans l'axe, il est posé au-dessus, passé
   * la coupure de l'axe. La page juge ce qui est hors échelle, et dit dans le `label` du point ce qu'il vaut.
   */
  offScale?: boolean;
  /** Rouge : ce point ne vaut pas les autres (un tour pas propre). Jaune, en losange : une erreur. La légende de la page dit ce que c'est. */
  tone?: 'loss' | 'incident';
  /** Ce que ce point a de particulier, dans l'infobulle (« arrêt au stand »). */
  note?: string;
  label?: ChartLabel;
  /** Phrases de l'infobulle, une par ligne sous la valeur du point (« Je dépasse Rossi, P5 à P4 »). */
  details?: readonly string[];
}

/** Ce qui s'écrit à côté d'un point : un chiffre et un signe sur une ligne, quelques mots sur une autre. */
export interface ChartLabel {
  /** Un écart, court (« +3,6 »), et son écriture complète pour l'infobulle (« +3,62 s »). */
  value?: string;
  fullValue?: string;
  tone?: Tone;
  sign?: ChartSign;
  /** Premiers à disparaître quand la place manque : l'infobulle les reprend dans `details`. */
  text?: string;
}

/** Un signe à côté d'un point, de la couleur de sa série : l'épée (attaque) ou le bouclier (défense) ; creux, moins fort (la pression seule). */
export interface ChartSign {
  shape: 'attack' | 'defense';
  hollow?: boolean;
}

export interface ChartSeries {
  id: string;
  /** Nom affiché dans la légende et l'infobulle (« Moi », « Vainqueur »). */
  name: string;
  /**
   * Couleur de la série. À fixer quand la série doit garder sa couleur d'un graphique à l'autre.
   * `reference` : la série à laquelle on se compare (le vainqueur), en gris, tiretée, points creux.
   */
  tone?: SeriesTone;
  points: readonly ChartPoint[];
  /** Avec `showValues` : la valeur écrite sur un point se clique (voir la vidéo du tour). `null` : ce point-là, non. */
  action?: (point: ChartPoint) => { label: string; onClick: () => void } | null;
}

export type ChartX =
  /** Axe du temps : `period` vient du PeriodSelect de la page, `end` est la date de fin (souvent aujourd'hui). */
  | { kind: 'time'; period: Period; end: number }
  /** Axe numérique : `label` nomme l'unité (« Tour »), affichée sous l'axe et dans l'infobulle. */
  /** `hideLabel` : le titre du graphique dit déjà ce que sont ces numéros ; le libellé reste lu par les lecteurs d'écran. */
  | { kind: 'number'; label: string; integer?: boolean; hideLabel?: boolean };

export interface ChartY {
  /** Unité de l'axe (« s », « min:s », « points »), affichée au-dessus de l'axe. */
  unit: string;
  /** Les graduations se lisent sans leur unité (« 1:52 » sous un titre qui dit « chrono »). */
  hideUnit?: boolean;
  /** Ce que mesure l'axe, seulement si le titre du graphique ne le dit pas déjà (pas d'intitulé en double). */
  label?: string;
  /** Écriture d'une graduation, sans l'unité (« 0,5 », « 1:32.0 ») ; `step` : le pas de l'axe, pour ne pas écrire de décimale inutile. */
  format: (value: number, step?: number) => string;
  /** Écriture complète d'une valeur dans l'infobulle ; par défaut `format` suivi de l'unité. */
  formatValue?: (value: number) => string;
  /** Écriture d'une valeur écrite sur son point (`showValues`) ; par défaut `format`. */
  formatPoint?: (value: number) => string;
  /** Force le zéro dans l'axe (pour un écart à une référence). */
  includeZero?: boolean;
  /** Valeurs entières seulement (positions, iRating). */
  integer?: boolean;
  /** Nombre de graduations visé (4 par défaut) : plus, pour lire de petits écarts sur une grande plage. */
  tickCount?: number;
}

export interface ChartReference {
  y: number;
  /** Nom court du repère (« ma moyenne »). */
  label: string;
}

/** Une rangée de valeurs sous les graduations (le vent de chaque course) : l'icône et l'unité une seule fois, à gauche.
 * Une rangée d'icônes (le ciel) se passe des deux. */
export interface ChartXRow {
  /** Ce que sont ces valeurs : l'icône le montre, ce nom est pour les lecteurs d'écran. */
  name: string;
  icon?: IconName;
  tone: 'sky' | 'wind' | 'track' | 'air' | 'rain';
  unit?: string;
  values: readonly {
    x: number;
    text: string;
    /** Dessinée à la place du texte, qui n'est plus lu qu'au survol et par les lecteurs d'écran. */
    icon?: IconName;
    /** Une flèche au-dessus de la valeur : sa direction (degrés depuis le haut, sens horaire) et sa force, de 0 à 1. */
    arrow?: { deg: number; strength: number };
  }[];
}

export interface ChartProps {
  /** Titre court qui dit ce que le graphique montre. */
  title: string;
  /** Masque le titre quand la carte qui contient le graphique le porte déjà (il reste lu par les lecteurs d'écran). */
  hideTitle?: boolean;
  info?: string;
  x: ChartX;
  y: ChartY;
  series: readonly ChartSeries[];
  /** Repères horizontaux en pointillés (une moyenne, un objectif). */
  references?: readonly ChartReference[];
  /** Ce que vaut un point (« 1 point = 1 course »). */
  pointMeaning?: string;
  /** Hauteur de la zone de tracé, en pixels. */
  height?: number;
  /** Texte affiché quand aucune donnée ne tombe dans la période. */
  empty?: string;
  /**
   * Colore l'espace entre deux séries (leurs `id`) : vert là où la première passe sous la seconde (un chrono plus bas
   * est du temps gagné), rouge là où elle est au-dessus. L'écart écrit va dans le `label` de chaque point.
   */
  between?: readonly [string, string];
  /**
   * Écrit la valeur sur chaque point (peu de points, valeurs à lire sans survoler) : au-dessus de la
   * courbe la plus haute, au-dessous de l'autre. Les graduations restent peu nombreuses. Tout est alors
   * écrit : ni infobulle ni curseur au survol, qui feraient croire à un clic.
   */
  showValues?: boolean;
  xRows?: readonly ChartXRow[];
  /** Légende des signes posés à côté des points, sur la même ligne que celle des tracés. */
  signs?: ReactNode;
}

type Shape = 'circle' | 'diamond' | 'square' | 'triangle';

// Chaque couleur de série a sa forme : l'identité ne repose jamais sur la couleur seule.
const SHAPES: Record<SeriesTone, Shape> = { main: 'circle', blue: 'diamond', amber: 'square', purple: 'triangle', reference: 'circle' };

const MARGIN = { top: 10, right: 14, bottom: 26 };
const VALUE_ROOM = 18; // place gardée au-dessus et au-dessous du tracé pour les valeurs écrites sur les points
const OFF_SCALE_ROW = 24; // hauteur d'une rangée de points hors échelle, au-dessus du tracé
const LABEL_ROOM = 5; // entre une étiquette et l'axe du bas
const RING_RADIUS = 8; // deux points confondus : celui de la série de comparaison entoure l'autre
const ROW_LINE = 24; // hauteur d'une rangée de valeurs sous les graduations
const ROW_ARROW = 46; // place des flèches au-dessus des valeurs
const ROW_ICON = 20;

/** Les morceaux de la courbe : ceux à l'échelle, et chaque liaison avec un point hors échelle. */
function runs(points: readonly ChartPoint[]): ChartPoint[][] {
  const pieces: ChartPoint[][] = [];
  points.forEach((point, i) => {
    const previous = points[i - 1];
    if (!previous) return;
    const last = pieces.at(-1);
    const apart = previous.offScale || point.offScale;
    if (last && !apart && !last.some((p) => p.offScale)) last.push(point);
    else pieces.push([previous, point]);
  });
  return pieces;
}

interface VisibleSeries extends Pick<ChartSeries, 'id' | 'name' | 'action'> {
  tone: SeriesTone;
  points: ChartPoint[];
}

/** La plus haute à cette abscisse ; à égalité, la première série : deux valeurs ne s'écrivent jamais du même côté. */
const isHighest = (series: readonly VisibleSeries[], rank: number, p: ChartPoint) =>
  series.every((other, i) => i === rank || other.points.every((q) => q.x !== p.x || q.y < p.y || (q.y === p.y && i > rank)));

/** Rangée d'un point hors échelle, à partir du tracé ; 0 : à l'échelle. À la même abscisse, le plus grand des deux est au-dessus. */
const offScaleRow = (series: readonly VisibleSeries[], p: ChartPoint) =>
  p.offScale ? 1 + series.filter((item) => item.points.some((q) => q.offScale && q.x === p.x && q.y < p.y)).length : 0;

/**
 * Pose l'étiquette de chaque point : au-dessus de la courbe la plus haute, au-dessous de l'autre, l'espace entre les
 * deux reste libre. La première série passe avant ; dans une série, les points qui ont des mots, puis les plus grands
 * écarts : ce sont eux qui restent quand tout ne tient pas.
 */
function layoutLabels(series: readonly VisibleSeries[], place: (p: ChartPoint) => { x: number; y: number }, edges: { left: number; right: number }) {
  const dots = series.flatMap((item) => item.points.map(place));
  const columns = [...new Set(dots.map((dot) => dot.x))].sort((a, b) => a - b);
  const apart = Math.min(...columns.slice(1).map((x, i) => x - (columns[i] ?? x)));
  const stacked = series.some((item) => item.points.some((p) => p.label && lineWidth(p.label) > apart - 4));
  const requests = series.flatMap((item, rank) =>
    item.points
      .flatMap((p) => {
        if (!p.label) return [];
        const others = series.flatMap((other) => (other === item ? [] : other.points.filter((q) => q.x === p.x)));
        const above = others.length > 0 ? isHighest(series, rank, p) : item.tone !== 'reference';
        const gap = Math.max(0, ...others.map((q) => Math.abs(q.y - p.y)));
        return [{ ...place(p), id: `${item.id}:${p.x}`, side: above ? ('above' as const) : ('below' as const), sizes: labelSizes(p.label, stacked), label: p.label, series: item.tone, stacked, gap }];
      })
      .sort((a, b) => Number(Boolean(b.label.text)) - Number(Boolean(a.label.text)) || b.gap - a.gap),
  );
  const lines = series.flatMap((item) => item.points.slice(1).map((p, i): Segment => [place(item.points[i] ?? p), place(p)]));
  return placePointLabels(requests, { lines, dots, ...edges });
}

/** Une flèche vers le haut, centrée : plus la force est grande, plus elle est longue et épaisse. */
function strengthArrow(strength: number): string {
  const half = 9 + 16.8 * strength;
  const stem = 1.2 + 2.2 * strength;
  const head = 4 + 4.8 * strength;
  const neck = -half + head * 1.6;
  return `M0 ${-half}L${head} ${neck}H${stem}V${half}H${-stem}V${neck}H${-head}Z`;
}

const POINT_RADIUS = 4;
const INCIDENT_RADIUS = 5.6;
const TONED_POINT = { loss: 'pointLoss', incident: 'pointIncident' } as const;
const POINT_ROOM = 2 * POINT_RADIUS + 3; // en dessous, deux points se cachent l'un l'autre
const Y_TICK_CHAR_WIDTH = 7.4; // chasse fixe en --font-size-sm

function Marker({ shape, cx, cy, r, className }: { shape: Shape; cx: number; cy: number; r: number; className?: string | undefined }) {
  switch (shape) {
    case 'circle':
      return <circle className={className} cx={cx} cy={cy} r={r} />;
    case 'square':
      return <rect className={className} x={cx - r * 0.9} y={cy - r * 0.9} width={r * 1.8} height={r * 1.8} rx={1} />;
    case 'diamond': {
      const d = r * 1.25;
      return <path className={className} d={`M${cx} ${cy - d}L${cx + d} ${cy}L${cx} ${cy + d}L${cx - d} ${cy}Z`} />;
    }
    case 'triangle': {
      const d = r * 1.25;
      return <path className={className} d={`M${cx} ${cy - d}L${cx + d} ${cy + d * 0.85}L${cx - d} ${cy + d * 0.85}Z`} />;
    }
  }
}

function Key({ tone }: { tone: SeriesTone }) {
  return (
    <svg className={styles.key} data-tone={tone} width="22" height="12" viewBox="0 0 22 12" aria-hidden="true">
      <line x1="0" y1="6" x2="22" y2="6" className={styles.keyLine} />
      <Marker shape={SHAPES[tone]} cx={11} cy={6} r={POINT_RADIUS} className={styles.keyPoint} />
    </svg>
  );
}

export function Chart({
  title,
  hideTitle = false,
  info,
  x,
  y,
  series,
  references = [],
  pointMeaning,
  height = 200,
  empty = 'Pas de données sur cette période.',
  between,
  showValues = false,
  xRows = [],
  signs,
}: ChartProps) {
  const titleId = useId();
  const [plotRef, width] = useElementWidth<HTMLDivElement>();
  const [activeX, setActiveX] = useState<number | null>(null);

  // Séries prêtes à tracer : couleur fixée, points de la période, triés par abscisse.
  const visible = useMemo(
    () =>
      series.map((item, index): VisibleSeries => {
        const tone = item.tone ?? SERIES_TONES[index % SERIES_TONES.length] ?? 'main';
        const inPeriod = x.kind === 'time' ? filterByPeriod(item.points, (p) => p.x, x.period, x.end) : [...item.points];
        const points = inPeriod.filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y)).sort((a, b) => a.x - b.x);
        return { id: item.id, name: item.name, tone, points, ...(item.action ? { action: item.action } : {}) };
      }),
    [series, x],
  );
  const xValues = useMemo(
    () => [...new Set(visible.flatMap((item) => item.points.map((p) => p.x)))].sort((a, b) => a - b),
    [visible],
  );
  const hasData = xValues.length > 0;
  // L'axe et le tableau couvrent aussi une abscisse sans point qui a une valeur dessous (une course sans chrono).
  const columns = useMemo(
    () => [...new Set([...xValues, ...xRows.flatMap((row) => row.values.map((v) => v.x))])].sort((a, b) => a - b),
    [xValues, xRows],
  );
  const hoverable = hasData && !showValues;

  const yAxis: Axis = useMemo(
    () =>
      linearAxis([...visible.flatMap((item) => item.points.filter((p) => !p.offScale).map((p) => p.y)), ...references.map((r) => r.y)], y.format, {
        ...(y.includeZero === undefined ? {} : { includeZero: y.includeZero }),
        ...(y.integer === undefined ? {} : { integer: y.integer }),
        ...(y.tickCount === undefined ? {} : { tickCount: y.tickCount }),
      }),
    [visible, references, y],
  );

  const marginLeft = Math.ceil(Math.max(...yAxis.ticks.map((tick) => tick.label.length), 2) * Y_TICK_CHAR_WIDTH) + 12;
  const plotWidth = Math.max(0, width - marginLeft - MARGIN.right);

  const xAxis: Axis = useMemo(() => {
    const maxTicks = Math.max(2, Math.floor(plotWidth / 64));
    if (x.kind === 'time') return timeAxis(xValues, x.period, x.end, maxTicks);
    // Axe numérique : il couvre juste les données (un tour 0 n'existe pas), avec une petite marge.
    const axis = linearAxis(columns, (value) => String(value), { tickCount: maxTicks, integer: x.integer ?? true });
    const first = columns[0] ?? axis.domain[0];
    const last = columns.at(-1) ?? axis.domain[1];
    const pad = (last - first) * 0.03 || 0.5;
    const ticks = axis.ticks.filter((tick) => tick.value >= first && tick.value <= last);
    // Le premier point (le tour 1) est gradué lui aussi, s'il ne colle pas à la graduation suivante.
    const [t0, t1] = ticks;
    if (t0 && t0.value > first && (t1 === undefined || t0.value - first >= (t1.value - t0.value) / 2)) {
      ticks.unshift({ value: first, label: String(first) });
    }
    return { domain: [first - pad, last + pad], ticks };
  }, [x, xValues, columns, plotWidth]);

  // Hauteurs comptées depuis le haut de l'échelle (0) : les points hors échelle sont au-dessus, donc négatives.
  const valueRoom = showValues ? VALUE_ROOM : 0;
  const offScaleRows = Math.max(0, ...visible.flatMap((item) => item.points.map((p) => offScaleRow(visible, p))));
  const labels = useMemo(
    () =>
      layoutLabels(
        visible,
        (p) => ({
          x: position(p.x, xAxis.domain, [marginLeft, marginLeft + plotWidth]),
          y: p.offScale ? -valueRoom - OFF_SCALE_ROW * offScaleRow(visible, p) : position(p.y, yAxis.domain, [height, 0]),
        }),
        { left: marginLeft + 8, right: marginLeft + plotWidth + MARGIN.right },
      ),
    [visible, xAxis, yAxis, marginLeft, plotWidth, height, valueRoom],
  );
  // Seul ce qui dépasse du tracé demande de la place : une étiquette plus bas en a déjà.
  const top = MARGIN.top - Math.min(-valueRoom - OFF_SCALE_ROW * offScaleRows, ...labels.map((label) => label.box.y0));
  const plotBottom = top + height;
  const bottom = plotBottom + Math.max(valueRoom, ...labels.map((label) => label.box.y1 - height + LABEL_ROOM));
  const plotTop = offScaleRows > 0 ? top - valueRoom - OFF_SCALE_ROW * offScaleRows : top;

  const px = (value: number) => position(value, xAxis.domain, [marginLeft, marginLeft + plotWidth]);
  const py = (value: number) => position(value, yAxis.domain, [plotBottom, top]); // le plus petit en bas, toujours
  const pointY = (p: ChartPoint) => (p.offScale ? top - valueRoom - OFF_SCALE_ROW * offScaleRow(visible, p) : py(p.y));

  const formatX = (value: number) =>
    x.kind === 'time' ? formatDate(value, 'day-month-year') : `${x.label} ${value}`;
  const formatY = (value: number) => y.formatValue?.(value) ?? `${y.format(value)}\u00a0${y.unit}`;

  const onPointerMove = (event: PointerEvent<SVGRectElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const ratio = bounds.width > 0 ? (event.clientX - bounds.left) / bounds.width : 0;
    const target = xAxis.domain[0] + ratio * (xAxis.domain[1] - xAxis.domain[0]);
    setActiveX(nearest(xValues, target));
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!hoverable) return;
    if (event.key === 'Escape') {
      setActiveX(null);
      return;
    }
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    const index = activeX === null ? -1 : xValues.indexOf(activeX);
    const next =
      event.key === 'ArrowRight'
        ? Math.min(xValues.length - 1, index + 1)
        : index === -1
          ? xValues.length - 1
          : Math.max(0, index - 1);
    setActiveX(xValues[next] ?? null);
  };

  const active =
    activeX === null
      ? null
      : {
          x: activeX,
          rows: visible.flatMap((item) => {
            const point = item.points.find((p) => p.x === activeX);
            return point ? [{ id: item.id, name: item.name, tone: item.tone, point }] : [];
          }),
        };
  // L'infobulle se range du côté opposé au point survolé, pour ne pas cacher ses voisins.
  const tooltipOnLeft = active !== null && px(active.x) > marginLeft + plotWidth / 2;
  const rowHeights = xRows.map((row) => ROW_LINE + (row.values.some((value) => value.arrow) ? ROW_ARROW : 0));
  const noteRoom = rowHeights.reduce((sum, height) => sum + height, 0);
  const svgHeight = bottom + MARGIN.bottom + noteRoom + (x.kind === 'number' && !x.hideLabel ? 18 : 0);

  // Valeurs écrites sur les points : deux points de la même abscisse qui se toucheraient se posent
  // côte à côte, les deux se voient.
  const sideBySide = (id: string, p: ChartPoint) => {
    if (!showValues) return 0;
    const near = visible.filter((o) => o.points.some((q) => q.x === p.x && Math.abs(py(q.y) - py(p.y)) < POINT_ROOM));
    return near.length > 1 ? (near.findIndex((o) => o.id === id) - (near.length - 1) / 2) * POINT_ROOM : 0;
  };
  // La série de comparaison entoure le point qui la cache : deux tours au même temps se voient tous les deux.
  const isCovered = (id: string, p: ChartPoint) =>
    visible.some((other) => other.id !== id && other.points.some((q) => q.x === p.x && Math.abs(pointY(q) - pointY(p)) < POINT_RADIUS));
  const plotted = (id: string | undefined) => visible.find((item) => item.id === id)?.points.map((p) => ({ at: p.x, x: px(p.x), y: pointY(p) })) ?? [];
  const area = between ? gapArea(plotted(between[0]), plotted(between[1])) : null;

  const drawn: ReactElement[] = [];
  // La série de comparaison passe dessous : quand deux points se confondent, c'est le mien qu'on voit.
  const inDrawingOrder = [...visible].sort((a, b) => Number(b.tone === 'reference') - Number(a.tone === 'reference'));
  for (const item of inDrawingOrder) {
    drawn.push(
      <g key={item.id} data-tone={item.tone}>
        {/* La courbe s'interrompt autour d'un point hors échelle : un trait estompé y mène, sa pente ne veut rien dire. */}
        {runs(item.points).map((run) => (
          <polyline
            key={run[0]?.x}
            className={run.some((p) => p.offScale) ? styles.lineOffScale : styles.line}
            points={run.map((p) => `${px(p.x) + sideBySide(item.id, p)},${pointY(p)}`).join(' ')}
          />
        ))}
        {item.points.map((p) => (
          <Marker
            key={p.x}
            shape={p.tone === 'incident' ? 'diamond' : SHAPES[item.tone]}
            cx={px(p.x) + sideBySide(item.id, p)}
            cy={pointY(p)}
            r={(item.tone === 'reference' && isCovered(item.id, p) ? RING_RADIUS : p.tone === 'incident' ? INCIDENT_RADIUS : POINT_RADIUS) + (p.x === activeX ? 2 : 0)}
            className={p.tone ? styles[TONED_POINT[p.tone]] : styles.point}
          />
        ))}
      </g>,
    );
  }
  // Valeurs écrites sur les points : au-dessus pour la série la plus haute à cette abscisse, au-dessous pour les autres.
  const valueEls = showValues
    ? visible.flatMap((item) =>
        item.points.map((p) => {
          const above = isHighest(visible, visible.indexOf(item), p);
          const key = `${item.id}:${p.x}`;
          const baseline = py(p.y) + (above ? -(POINT_RADIUS + 6) : POINT_RADIUS + 14);
          const text = (
            <text key={key} className={styles.pointValue} data-tone={item.tone} x={px(p.x)} y={baseline} textAnchor="middle">
              {(y.formatPoint ?? y.format)(p.y)}
            </text>
          );
          const action = item.action?.(p);
          if (!action) return text;
          // La cible couvre la valeur et son point.
          const [from, to] = above ? [baseline - 14, py(p.y) + 8] : [py(p.y) - 8, baseline + 6];
          return (
            <g
              key={key}
              className={styles.pointAction}
              role="button"
              tabIndex={0}
              aria-label={action.label}
              onClick={action.onClick}
              onKeyDown={(event) => {
                if (event.key !== 'Enter' && event.key !== ' ') return;
                event.preventDefault();
                action.onClick();
              }}
            >
              <title>{action.label}</title>
              <rect x={px(p.x) - 32} y={from} width={64} height={to - from} rx={6} />
              {text}
            </g>
          );
        }),
      )
    : [];
  const described = visible.flatMap((item) => item.points.flatMap((p) => (p.details?.length ? [{ id: `${item.id}:${p.x}`, at: p.x, name: item.name, details: p.details }] : [])));
  return (
    <figure className={styles.figure} aria-labelledby={titleId}>
      <figcaption className={styles.head}>
        <span id={titleId} className={hideTitle ? styles.srOnly : styles.title}>
          {title}
          {info && !hideTitle && <InfoTip text={info} />}
        </span>
        {/* Légende dès qu'il y a plus d'un tracé à distinguer : deux séries, ou une série et un repère. */}
        {visible.length + references.length > 1 && (
          <ul className={styles.legend} aria-label="Légende">
            {visible.map((item) => (
              <li key={item.id}>
                <Key tone={item.tone} />
                {item.name}
              </li>
            ))}
            {references.map((reference) => (
              <li key={reference.label}>
                <svg className={styles.key} width="22" height="12" viewBox="0 0 22 12" aria-hidden="true">
                  <line x1="0" y1="6" x2="22" y2="6" className={styles.reference} />
                </svg>
                {reference.label}
              </li>
            ))}
          </ul>
        )}
        {signs}
      </figcaption>
      {!y.hideUnit && <div className={styles.axisTitle}>{y.label ? `${y.label} (${y.unit})` : y.unit}</div>}
      <div
        ref={plotRef}
        className={styles.plot}
        tabIndex={hoverable ? 0 : -1}
        role="group"
        aria-label={hoverable ? `${title}. Flèches gauche et droite pour lire les valeurs.` : title}
        onKeyDown={onKeyDown}
        onBlur={() => setActiveX(null)}
      >
        {width > 0 && (
          <svg width={width} height={svgHeight} role={visible.some((item) => item.action) ? 'group' : 'img'} aria-labelledby={titleId}>
            {yAxis.ticks.map((tick) => (
              <g key={tick.value}>
                {hasData && (
                  <line className={styles.grid} x1={marginLeft} x2={marginLeft + plotWidth} y1={py(tick.value)} y2={py(tick.value)} />
                )}
                {hasData && (
                  <text className={styles.yTick} x={marginLeft - 8} y={py(tick.value)} dy="0.35em" textAnchor="end">
                    {tick.label}
                  </text>
                )}
              </g>
            ))}
            {xAxis.ticks.map((tick) => (
              <g key={tick.value}>
                {hasData && <line className={styles.grid} x1={px(tick.value)} x2={px(tick.value)} y1={plotTop} y2={bottom} />}
                <text className={styles.xTick} x={px(tick.value)} y={bottom + 17} textAnchor="middle">
                  {tick.label}
                </text>
              </g>
            ))}
            <line className={styles.axis} x1={marginLeft} x2={marginLeft} y1={top} y2={bottom} />
            <line className={styles.axis} x1={marginLeft} x2={marginLeft + plotWidth} y1={bottom} y2={bottom} />
            {/* La coupure de l'axe dit que les points du dessus ne sont pas à l'échelle. */}
            {offScaleRows > 0 && (
              <path className={styles.axisBreak} d={`M${marginLeft} ${top}v-3l-5 -3l10 -5l-5 -3V${plotTop}`} />
            )}
            {x.kind === 'number' && !x.hideLabel && (
              <text className={styles.xTitle} x={marginLeft + plotWidth / 2} y={bottom + 36 + noteRoom} textAnchor="middle">
                {x.label}
              </text>
            )}
            {hasData &&
              xRows.map((row, i) => {
                const rowTop = bottom + MARGIN.bottom + rowHeights.slice(0, i).reduce((sum, height) => sum + height, 0);
                const hasArrows = row.values.some((value) => value.arrow);
                const baseline = rowTop + (hasArrows ? ROW_ARROW : 0) + 16;
                return (
                  <g key={row.tone} className={styles.xRow} data-tone={row.tone}>
                    {row.icon && (
                      <svg className={styles.xRowIcon} x={marginLeft - 34} y={hasArrows ? rowTop + 14 : baseline - 14} width={ROW_ICON} height={ROW_ICON} viewBox="0 0 24 24">
                        {iconShape(row.icon)}
                      </svg>
                    )}
                    {row.unit && (
                      <text x={marginLeft - 10} y={baseline} textAnchor="end">
                        {row.unit}
                      </text>
                    )}
                    {row.values.map((value) => (
                      <g key={value.x}>
                        {value.arrow && <path transform={`translate(${px(value.x)} ${rowTop + 24}) rotate(${value.arrow.deg})`} d={strengthArrow(value.arrow.strength)} />}
                        {value.icon ? (
                          <svg className={styles.xRowIcon} x={px(value.x) - ROW_ICON / 2} y={baseline - 14} width={ROW_ICON} height={ROW_ICON} viewBox="0 0 24 24">
                            <title>{value.text}</title>
                            <rect className={styles.xRowHit} width="24" height="24" />
                            {iconShape(value.icon)}
                          </svg>
                        ) : (
                          <text x={px(value.x)} y={baseline} textAnchor="middle">
                            {value.text}
                          </text>
                        )}
                      </g>
                    ))}
                  </g>
                );
              })}
            {hasData &&
              references.map((reference) => (
                <line
                  key={reference.label}
                  className={styles.reference}
                  x1={marginLeft}
                  x2={marginLeft + plotWidth}
                  y1={py(reference.y)}
                  y2={py(reference.y)}
                />
              ))}
            {area && <path className={styles.area} data-tone="loss" d={area.loss} />}
            {area && <path className={styles.area} data-tone="gain" d={area.gain} />}
            {active && <line className={styles.crosshair} x1={px(active.x)} x2={px(active.x)} y1={plotTop} y2={bottom} />}
            {drawn}
            {valueEls}
            <g transform={`translate(0 ${top})`}>
              {labels.map(({ id, label, series: tone, side, stacked, size, box }) => (
                <PointLabel key={id} label={label} series={tone} side={side} stacked={stacked} size={size} box={box} />
              ))}
            </g>
            {hoverable && (
              <rect
                className={styles.hit}
                x={marginLeft}
                y={0}
                width={plotWidth}
                height={bottom}
                onPointerDown={onPointerMove}
                onPointerMove={onPointerMove}
                // Le doigt levé, l'infobulle reste : elle se ferme en touchant ailleurs (onBlur). Un doigt qui fait défiler la page la ferme.
                onPointerCancel={() => setActiveX(null)}
                onPointerLeave={(event) => event.pointerType !== 'touch' && setActiveX(null)}
              />
            )}
          </svg>
        )}
        {!hasData && <p className={styles.empty}>{empty}</p>}
        {active && active.rows.length > 0 && (
          <div
            className={styles.tooltip}
            role="status"
            style={
              tooltipOnLeft
                ? { left: marginLeft + 8, top: top + 4, maxWidth: plotWidth - 16 }
                : { right: MARGIN.right + 8, top: top + 4, maxWidth: plotWidth - 16 }
            }
          >
            <div className={styles.tooltipTitle}>{formatX(active.x)}</div>
            {active.rows.map(({ id, name, tone, point }) => (
              <Fragment key={id}>
                <div className={styles.tooltipRow}>
                  <Key tone={tone} />
                  <strong>{formatY(point.y)}</strong>
                  {point.label?.fullValue && <strong data-tone={point.label.tone}>{point.label.fullValue}</strong>}
                  {visible.length > 1 && <span>{name}</span>}
                  {point.note && <span>· {point.note}</span>}
                </div>
                {point.details?.map((detail) => (
                  <div key={detail} className={styles.tooltipDetail}>
                    {detail}
                  </div>
                ))}
              </Fragment>
            ))}
          </div>
        )}
      </div>
      {pointMeaning && hasData && <p className={styles.caption}>{pointMeaning}</p>}
      {/* Les mêmes valeurs en tableau, pour les lecteurs d'écran : l'infobulle n'est jamais le seul accès. */}
      {hasData && (
        <table className={styles.srOnly}>
          <caption>{title}</caption>
          <thead>
            <tr>
              <th scope="col">{x.kind === 'time' ? 'Date' : x.label}</th>
              {visible.map((item) => (
                <th key={item.id} scope="col">
                  {item.name}
                </th>
              ))}
              {xRows.map((row) => (
                <th key={row.name} scope="col">
                  {row.unit ? `${row.name} (${row.unit})` : row.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {columns.map((value) => (
              <tr key={value}>
                <th scope="row">{formatX(value)}</th>
                {visible.map((item) => {
                  const point = item.points.find((p) => p.x === value);
                  return <td key={item.id}>{point ? [formatY(point.y), point.label?.fullValue, point.offScale && 'hors échelle', point.note].filter(Boolean).join(', ') : ''}</td>;
                })}
                {xRows.map((row) => (
                  <td key={row.name}>{row.values.find((v) => v.x === value)?.text}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {/* Les phrases à part : un tableau ne se laisse pas réduire à un pixel, une longue ligne élargirait la page. */}
      {described.length > 0 && (
        <ul className={styles.srOnly}>
          {described.map(({ id, at, name, details }) => (
            <li key={id}>{`${formatX(at)}, ${name} : ${details.join(' ; ')}`}</li>
          ))}
        </ul>
      )}
    </figure>
  );
}
