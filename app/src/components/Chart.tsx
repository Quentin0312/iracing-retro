// Le composant graphique de l'appli : le seul. Tout graphique en courbe passe par lui, pour que
// les règles de la spec soient appliquées d'office, sans que chaque page ait à y penser :
//   - titre court, axes gradués avec leur unité, légende dès qu'il y a deux séries ;
//   - quadrillage léger sur les deux axes, graduations rondes, repères de temps selon la période ;
//   - chaque point est dessiné (on voit combien de données il y a), valeur au survol et au clavier ;
//   - axe jamais inversé : le plus petit est en bas, aucune option ne le retourne ;
//   - un seul axe vertical (jamais deux échelles sur le même graphique).
import { useId, useMemo, useState, type KeyboardEvent, type PointerEvent, type ReactElement, type ReactNode } from 'react';
import type { MarkTone, SeriesTone } from '@/design/tones';
import { SERIES_TONES } from '@/design/tones';
import { formatDate } from '@/lib/format';
import { filterByPeriod, type Period } from '@/lib/period';
import { linearAxis, nearest, placeGroups, position, positionInGroup, timeAxis, type Axis, type AxisGroup, type PlacedGroup } from '@/lib/scales';
import { useElementWidth } from '@/lib/useElementWidth';
import { Icon, iconShape, type IconName } from './Icon';
import { InfoTip } from './InfoTip';
import styles from './Chart.module.css';

export interface ChartPoint {
  /** Abscisse : une date en millisecondes (axe du temps) ou un nombre (tour, virage…). */
  x: number;
  y: number;
  /**
   * Hors échelle (un tour avec arrêt au stand) : le point ne compte pas dans l'axe, il est posé au-dessus, passé
   * la coupure de l'axe, avec sa valeur écrite. La page juge ce qui est hors échelle (`splitSlowLaps`).
   */
  offScale?: boolean;
  /** Rouge : ce point ne vaut pas les autres (un tour pas propre). La légende de la page dit ce que c'est. */
  tone?: 'loss';
  /** Ce que ce point a de particulier, dans l'infobulle (« arrêt au stand »). */
  note?: string;
}

/**
 * Contexte d'un point, dessiné comme une bande le long de la courbe, de la couleur de la série :
 * pleine au-dessus, perlée au-dessous (vocabulaire de la course : au-dessus = je mets la pression,
 * au-dessous = je suis sous pression). La légende de la page dit ce que veut dire chaque bande.
 */
export interface ChartBand {
  x: number;
  above?: boolean;
  below?: boolean;
  /** Ce que dit la bande, repris dans l'infobulle (« je mets la pression 100 % du tour »). */
  description?: string;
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
  bands?: readonly ChartBand[];
  /** Avec `showValues` : la valeur écrite sur un point se clique (voir la vidéo du tour). `null` : ce point-là, non. */
  action?: (point: ChartPoint) => { label: string; onClick: () => void } | null;
}

/**
 * Repère posé sur un point (`on`, il remplace le point), au-dessus ou au-dessous : un dépassement
 * (triangle), une erreur (losange), une attaque ou défense probable (carré creux). Mêmes formes et
 * couleurs que la frise « Mes moments ».
 */
export interface ChartMark {
  x: number;
  y: number;
  shape: 'up' | 'down' | 'diamond' | 'square';
  tone: MarkTone;
  place?: 'on' | 'above' | 'below';
  /** Quelques mots écrits à côté du repère (« V1 »), et un chiffre dessous, de la couleur du repère. */
  label?: string;
  detail?: string;
  /** Phrase complète, dans l'infobulle et pour les lecteurs d'écran. */
  description: string;
}

export type ChartX =
  /** Axe du temps : `period` vient du PeriodSelect de la page, `end` est la date de fin (souvent aujourd'hui). */
  | { kind: 'time'; period: Period; end: number }
  /**
   * Axe numérique : `label` nomme l'unité (« Tour »), affichée sous l'axe et dans l'infobulle.
   * `hideLabel` : le titre du graphique dit déjà ce que sont ces numéros ; le libellé reste lu par les lecteurs d'écran.
   * `groups` : les abscisses 1, 2, 3… vont par groupes qui se suivent (les courses de chaque semaine). Le nom du groupe
   * est écrit au-dessus de sa part du tracé, ses numéros repartent de 1 et la courbe s'interrompt d'un groupe à l'autre.
   */
  | { kind: 'number'; label: string; integer?: boolean; hideLabel?: boolean; groups?: readonly AxisGroup[] };

export interface ChartY {
  /** Unité de l'axe (« s », « min:s », « points ») : toujours affichée au-dessus de l'axe. */
  unit: string;
  /** Ce que mesure l'axe, seulement si le titre du graphique ne le dit pas déjà (pas d'intitulé en double). */
  label?: string;
  /** Écriture d'une graduation, sans l'unité (« 0,5 », « 1:32.0 »). */
  format: (value: number) => string;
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
  marks?: readonly ChartMark[];
  /**
   * Écrit la valeur sur chaque point (peu de points, valeurs à lire sans survoler) : au-dessus de la
   * courbe la plus haute, au-dessous de l'autre. Les graduations restent peu nombreuses. Tout est alors
   * écrit : ni infobulle ni curseur au survol, qui feraient croire à un clic. Trop de points pour la largeur, les
   * valeurs se chevaucheraient : elles se lisent alors au survol, comme sur les autres graphiques, et un clic y
   * ouvre la même chose.
   */
  showValues?: boolean;
  /** Rangées de valeurs sous les graduations ; dans l'infobulle quand elles se toucheraient. */
  xRows?: readonly ChartXRow[];
  /** Légende des signes posés sur les courbes (bandes, repères), sur la même ligne que celle des tracés. */
  signs?: ReactNode;
}

type Shape = 'circle' | 'diamond' | 'square' | 'triangle';

// Chaque couleur de série a sa forme : l'identité ne repose jamais sur la couleur seule.
const SHAPES: Record<SeriesTone, Shape> = { main: 'circle', blue: 'diamond', amber: 'square', purple: 'triangle', reference: 'circle' };

const MARGIN = { top: 10, right: 14, bottom: 26 };
const BAND_OFFSET = 9; // écart entre le point et sa bande de contexte, en pixels
const BAND_CLEARANCE = 5; // entre une bande et l'axe du bas
const BAND_HALF = 8; // demi-longueur du trait d'une bande, en pixels
const MARK_STEP = 15; // écart entre deux repères empilés au-dessus ou au-dessous d'un point
const LABEL_LINE = 14; // hauteur d'une ligne de texte d'un repère
const VALUE_ROOM = 18; // place gardée au-dessus et au-dessous du tracé pour les valeurs écrites sur les points
const OFF_SCALE_ROW = 24; // hauteur d'une rangée de points hors échelle, au-dessus du tracé
const OFF_SCALE_VALUE = 76; // place d'une valeur hors échelle à côté de son point
const ROW_LINE = 24; // hauteur d'une rangée de valeurs sous les graduations
const ROW_ARROW = 46; // place des flèches au-dessus des valeurs
const ROW_ICON = 20;
const VALUE_COLUMN = 54; // largeur d'une valeur écrite sur son point : plus serrés, deux points mêlent les leurs
const ROW_COLUMN = 44; // largeur d'une valeur sous les graduations, flèche du vent comprise
const TICK_COLUMN = 24; // largeur d'un numéro
const GROUP_ROW = 24; // hauteur du nom des groupes, au-dessus du tracé
const GROUP_CHAR_WIDTH = 6.6; // moyenne en --font-size-sm
const GROUP_LABEL_PAD = 8;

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

/** Les points de chaque groupe d'abscisses, à part : aucune courbe ne relie deux groupes. */
function segments(points: readonly ChartPoint[], groupOf: (x: number) => object | undefined): ChartPoint[][] {
  const pieces: ChartPoint[][] = [];
  points.forEach((point, i) => {
    const previous = points[i - 1];
    if (previous && groupOf(previous.x) === groupOf(point.x)) pieces.at(-1)?.push(point);
    else pieces.push([point]);
  });
  return pieces;
}

/** Une flèche vers le haut, centrée : plus la force est grande, plus elle est longue et épaisse. */
function strengthArrow(strength: number): string {
  const half = 9 + 16.8 * strength;
  const stem = 1.2 + 2.2 * strength;
  const head = 4 + 4.8 * strength;
  const neck = -half + head * 1.6;
  return `M0 ${-half}L${head} ${neck}H${stem}V${half}H${-stem}V${neck}H${-head}Z`;
}

function MarkShape({ mark, cx, cy }: { mark: ChartMark; cx: number; cy: number }) {
  const r = 6;
  switch (mark.shape) {
    case 'up':
      return <path className={styles.mark} data-tone={mark.tone} d={`M${cx} ${cy - r}L${cx + r} ${cy + r * 0.8}L${cx - r} ${cy + r * 0.8}Z`} />;
    case 'down':
      return <path className={styles.mark} data-tone={mark.tone} d={`M${cx - r} ${cy - r * 0.8}L${cx + r} ${cy - r * 0.8}L${cx} ${cy + r}Z`} />;
    case 'diamond':
      return <path className={styles.mark} data-tone={mark.tone} d={`M${cx} ${cy - r - 1}L${cx + r + 1} ${cy}L${cx} ${cy + r + 1}L${cx - r - 1} ${cy}Z`} />;
    case 'square':
      return <rect className={styles.markHollow} data-tone={mark.tone} x={cx - r + 1} y={cy - r + 1} width={2 * r - 2} height={2 * r - 2} />;
  }
}
const POINT_RADIUS = 4;
const POINT_ROOM = 2 * POINT_RADIUS + 3; // en dessous, deux points se cachent l'un l'autre
/** La série de comparaison écarte un peu plus ses bandes : deux courbes proches ne les confondent pas. */
const bandOffset = (tone: SeriesTone) => (tone === 'reference' ? BAND_OFFSET + 5 : BAND_OFFSET);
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

/** Une valeur des rangées du dessous, quand elle se lit dans l'infobulle : son icône, sa flèche, son texte. */
function RowNote({ row, value }: { row: ChartXRow; value: ChartXRow['values'][number] }) {
  const icon = value.icon ?? row.icon;
  return (
    <span className={`${styles.xRow} ${styles.tooltipNote}`} data-tone={row.tone}>
      {icon && <Icon name={icon} size={16} />}
      {value.arrow && (
        <svg width="18" height="18" viewBox="-27 -27 54 54" aria-hidden="true">
          <path transform={`rotate(${value.arrow.deg})`} d={strengthArrow(value.arrow.strength)} />
        </svg>
      )}
      <span className={value.icon ? styles.srOnly : undefined}>{[value.text, row.unit].filter(Boolean).join('\u00a0')}</span>
    </span>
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
  marks = [],
  showValues: valuesWanted = false,
  xRows: everyRow = [],
  signs,
}: ChartProps) {
  const titleId = useId();
  const [plotRef, width] = useElementWidth<HTMLDivElement>();
  const [activeX, setActiveX] = useState<number | null>(null);

  // Séries prêtes à tracer : couleur fixée, points de la période, triés par abscisse.
  const visible = useMemo(
    () =>
      series.map((item, index) => {
        const tone = item.tone ?? SERIES_TONES[index % SERIES_TONES.length] ?? 'main';
        const inPeriod = x.kind === 'time' ? filterByPeriod(item.points, (p) => p.x, x.period, x.end) : [...item.points];
        const points = inPeriod.filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y)).sort((a, b) => a.x - b.x);
        return { id: item.id, name: item.name, tone, points, bands: item.bands ?? [], action: item.action };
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
    () => [...new Set([...xValues, ...everyRow.flatMap((row) => row.values.map((v) => v.x))])].sort((a, b) => a - b),
    [xValues, everyRow],
  );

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
  const xRange = [marginLeft, marginLeft + plotWidth] as const;

  const groupLabelWidth = (label: string) => label.length * GROUP_CHAR_WIDTH + 2 * GROUP_LABEL_PAD;
  const groups = x.kind === 'number' && x.groups ? placeGroups(x.groups, plotWidth, groupLabelWidth) : [];
  const groupOf = (value: number) => groups.find((group) => value < group.first + group.count);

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
  const xTicks =
    groups.length === 0
      ? xAxis.ticks
      : groups.flatMap((group) => {
          const every = Math.max(1, Math.ceil(TICK_COLUMN / ((group.right - group.left) / group.count)));
          return Array.from({ length: Math.ceil(group.count / every) }, (_, i) => ({ value: group.first + i * every, label: String(1 + i * every) }));
        });
  const px = (value: number) => {
    const group = groupOf(value);
    return group ? marginLeft + positionInGroup(group, value) : position(value, xAxis.domain, xRange);
  };
  // Ce qui n'a pas la place d'être écrit (les valeurs sur les points, les rangées sous les graduations, le nom d'un
  // groupe) se lit au survol.
  const spacing = (values: readonly number[]) => (width > 0 ? Math.min(...values.slice(1).map((value, i) => px(value) - px(values[i] ?? value))) : Infinity);
  const nameFits = (group: PlacedGroup) => group.right - group.left >= groupLabelWidth(group.label);
  const showValues = valuesWanted && spacing(xValues) >= VALUE_COLUMN && groups.every(nameFits);
  const xRows = everyRow.every((row) => spacing(row.values.map((value) => value.x)) >= ROW_COLUMN) ? everyRow : [];
  const hoverable = hasData && !showValues;

  // Points hors échelle : une rangée par série au-dessus du tracé, pour que deux séries ne se cachent pas.
  const offScaleRows = visible.filter((item) => item.points.some((p) => p.offScale)).map((item) => item.id);
  const offScaleRowOf = (mark: ChartMark) =>
    visible.find((item) => item.points.some((p) => p.offScale && p.x === mark.x && p.y === mark.y))?.id;
  // Hauteur des repères au-dessus de leur point : leur pile, puis les lignes de leur texte.
  const markRoom = (mark: ChartMark) => {
    const here = marks.filter((o) => o.x === mark.x && o.y === mark.y);
    const lines = Math.max(0, ...here.map((o) => Number(Boolean(o.label)) + Number(Boolean(o.detail))));
    return BAND_OFFSET + 8 + here.filter((o) => o.place === 'above').length * MARK_STEP + (lines > 0 ? 11 + lines * LABEL_LINE : 0);
  };
  const offScaleTop = MARGIN.top + (groups.length > 0 ? GROUP_ROW : 0) + Math.max(0, ...marks.filter((m) => offScaleRowOf(m) !== undefined).map(markRoom));
  const top =
    offScaleTop +
    offScaleRows.length * OFF_SCALE_ROW +
    (showValues ? VALUE_ROOM : 0) +
    // Seul ce qui dépasse du tracé demande de la place : un point plus bas en a déjà au-dessus de lui.
    Math.max(0, ...marks.filter((m) => offScaleRowOf(m) === undefined).map((m) => markRoom(m) - position(m.y, yAxis.domain, [height, 0])));
  const plotBottom = top + height;
  // Une bande sous un point du bas du tracé descend sous lui : l'axe s'écarte, elle ne touche pas les graduations.
  const lowestBand = Math.max(
    0,
    ...visible.flatMap((item) =>
      item.bands.flatMap((band) => {
        const point = band.below ? item.points.find((p) => p.x === band.x && !p.offScale) : undefined;
        return point ? [position(point.y, yAxis.domain, [plotBottom, top]) + bandOffset(item.tone) + BAND_CLEARANCE] : [];
      }),
    ),
  );
  const bottom = Math.max(
    plotBottom + (marks.some((m) => m.place === 'below') ? MARK_STEP : 0) + (showValues ? VALUE_ROOM : 0),
    lowestBand,
  );
  const yRange = [plotBottom, top] as const; // le plus petit en bas, toujours
  const py = (value: number) => position(value, yAxis.domain, yRange);
  const offScaleY = (id: string) => offScaleTop + (offScaleRows.indexOf(id) + 0.5) * OFF_SCALE_ROW;
  const pointY = (id: string, p: ChartPoint) => (p.offScale ? offScaleY(id) : py(p.y));
  const plotTop = offScaleRows.length > 0 ? offScaleTop : top;

  const formatX = (value: number) => {
    if (x.kind === 'time') return formatDate(value, 'day-month-year');
    const group = groupOf(value);
    return group ? `${x.label} ${value - group.first + 1}, ${group.label}` : `${x.label} ${value}`;
  };
  const formatY = (value: number) => y.formatValue?.(value) ?? `${y.format(value)}\u00a0${y.unit}`;

  const onPointerMove = (event: PointerEvent<SVGRectElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const target = marginLeft + event.clientX - bounds.left;
    const closest = nearest(xValues.map(px), target);
    setActiveX(xValues.find((value) => px(value) === closest) ?? null);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!hoverable) return;
    if (event.key === 'Escape') {
      setActiveX(null);
      return;
    }
    if (event.key === 'Enter' && activeAction) {
      event.preventDefault();
      activeAction.onClick();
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
            const band = item.bands.find((b) => b.x === activeX);
            return point ? [{ id: item.id, name: item.name, tone: item.tone, y: point.y, action: item.action?.(point) ?? null, context: [point.note, band?.description].filter(Boolean).join(' · ') }] : [];
          }),
          marks: marks.filter((m) => m.x === activeX),
          notes: xRows.length > 0 ? [] : everyRow.flatMap((row) => row.values.filter((value) => value.x === activeX).map((value) => ({ row, value }))),
        };
  const activeAction = active?.rows.find((row) => row.action)?.action ?? null;
  // L'infobulle se range du côté opposé au point survolé, pour ne pas cacher ses voisins.
  const tooltipOnLeft = active !== null && px(active.x) > marginLeft + plotWidth / 2;
  const rowHeights = xRows.map((row) => ROW_LINE + (row.values.some((value) => value.arrow) ? ROW_ARROW : 0));
  const noteRoom = rowHeights.reduce((sum, height) => sum + height, 0);
  const svgHeight = bottom + MARGIN.bottom + noteRoom + (x.kind === 'number' && !x.hideLabel ? 18 : 0);

  // Une bande est un trait court collé à son point, au-dessus ou au-dessous : elle appartient à son
  // point seul et ne croise jamais la courbe, même quand deux courbes se croisent.
  // Quand plusieurs séries ont un trait au même tour, chacune décale le sien sur le côté (la première
  // à gauche) : deux points confondus gardent chacun leurs traits visibles.
  const withBands = visible.filter((item) => item.bands.length > 0).map((item) => item.id);
  const bandShift = (id: string, x0: number) => {
    const here = withBands.filter((other) => visible.find((v) => v.id === other)?.bands.some((b) => b.x === x0));
    const i = here.indexOf(id);
    return here.length > 1 ? (i - (here.length - 1) / 2) * (2 * BAND_HALF + 3) : 0;
  };
  const bandPath = (id: string, points: readonly ChartPoint[], x0: number, offset: number, shift = 0) => {
    const point = points.find((p) => p.x === x0);
    if (!point) return '';
    const y = pointY(id, point) + offset;
    const x = px(x0) + shift;
    return `${(x - BAND_HALF).toFixed(1)},${y.toFixed(1)} ${(x + BAND_HALF).toFixed(1)},${y.toFixed(1)}`;
  };
  const isOn = (p: ChartPoint) => marks.some((m) => (m.place ?? 'on') === 'on' && m.x === p.x && m.y === p.y);

  // Valeurs écrites sur les points : deux points de la même abscisse qui se toucheraient se posent
  // côte à côte, les deux se voient.
  const sideBySide = (id: string, p: ChartPoint) => {
    if (!showValues) return 0;
    const near = visible.filter((o) => o.points.some((q) => q.x === p.x && Math.abs(py(q.y) - py(p.y)) < POINT_ROOM));
    return near.length > 1 ? (near.findIndex((o) => o.id === id) - (near.length - 1) / 2) * POINT_ROOM : 0;
  };
  // La valeur d'un point hors échelle est écrite à sa droite, à sa gauche au bord du tracé, si la place est libre.
  const isLastRoom = (p: ChartPoint) => px(p.x) + OFF_SCALE_VALUE > marginLeft + plotWidth;
  const hasValueRoom = (points: readonly ChartPoint[], p: ChartPoint) =>
    points.every((o) => {
      const distance = isLastRoom(p) ? px(p.x) - px(o.x) : px(o.x) - px(p.x);
      return !o.offScale || distance <= 0 || distance > OFF_SCALE_VALUE;
    });

  const drawn: ReactElement[] = [];
  // La série de comparaison passe dessous : quand deux points se confondent, c'est le mien qu'on voit.
  const inDrawingOrder = [...visible].sort((a, b) => Number(b.tone === 'reference') - Number(a.tone === 'reference'));
  for (const item of inDrawingOrder) {
    drawn.push(
      <g key={item.id} data-tone={item.tone}>
        {item.bands.map((band) => (
          <g key={band.x}>
            {band.above && <polyline className={styles.bandAbove} points={bandPath(item.id, item.points, band.x, -bandOffset(item.tone), bandShift(item.id, band.x))} />}
            {band.below && <polyline className={styles.bandBelow} points={bandPath(item.id, item.points, band.x, bandOffset(item.tone), bandShift(item.id, band.x))} />}
          </g>
        ))}
        {/* La courbe s'interrompt autour d'un point hors échelle : un trait estompé y mène, sa pente ne veut rien dire. */}
        {segments(item.points, groupOf).flatMap(runs).map((run) => (
          <polyline
            key={run[0]?.x}
            className={run.some((p) => p.offScale) ? styles.lineOffScale : styles.line}
            points={run.map((p) => `${px(p.x) + sideBySide(item.id, p)},${pointY(item.id, p)}`).join(' ')}
          />
        ))}
        {item.points.filter((p) => !isOn(p)).map((p) => (
          <Marker
            key={p.x}
            shape={SHAPES[item.tone]}
            cx={px(p.x) + sideBySide(item.id, p)}
            cy={pointY(item.id, p)}
            r={p.x === activeX ? POINT_RADIUS + 2 : POINT_RADIUS}
            className={p.tone ? styles.pointLoss : styles.point}
          />
        ))}
        {!showValues &&
          item.points.filter((p) => p.offScale && hasValueRoom(item.points, p)).map((p) => {
            const before = isLastRoom(p);
            return (
              <text
                key={p.x}
                className={styles.pointValue}
                data-tone={item.tone}
                x={px(p.x) + (before ? -12 : 12)}
                y={pointY(item.id, p)}
                dy="0.35em"
                textAnchor={before ? 'end' : 'start'}
              >
                {y.formatValue?.(p.y) ?? y.format(p.y)}
              </text>
            );
          })}
      </g>,
    );
  }
  // Valeurs écrites sur les points : au-dessus pour la série la plus haute à cette abscisse, au-dessous pour les autres.
  const valueEls = showValues
    ? visible.flatMap((item) =>
        item.points.map((p) => {
          // À égalité, la première série écrit la sienne au-dessus : jamais deux valeurs l'une sur l'autre.
          const rank = visible.indexOf(item);
          const above = visible.every((o, i) => i === rank || o.points.every((q) => q.x !== p.x || q.y < p.y || (q.y === p.y && i > rank)));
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
  // Repères : sur le point, puis empilés au-dessus (au-delà de la bande) ou au-dessous.
  const stack = new Map<string, number>();
  // Le texte d'un repère posé sur le point passe au-dessus des repères empilés au-dessus de ce point.
  const aboveAt = (x: number) => marks.filter((m) => m.place === 'above' && m.x === x).length;
  const markEls = marks.map((mark, i) => {
    const place = mark.place ?? 'on';
    const key = `${mark.x}:${place}`;
    const rank = stack.get(key) ?? 0;
    stack.set(key, rank + 1);
    const cx = px(mark.x);
    const shift = place === 'on' ? 0 : (BAND_OFFSET + 8 + rank * MARK_STEP) * (place === 'above' ? -1 : 1);
    const offScaleRow = offScaleRowOf(mark);
    const cy = (offScaleRow === undefined ? py(mark.y) : offScaleY(offScaleRow)) + shift;
    const stacked = place === 'on' && aboveAt(mark.x) > 0 ? 8 + aboveAt(mark.x) * MARK_STEP : 0;
    const textBottom = place === 'below' ? cy + 20 : cy - 11 - (place === 'on' ? BAND_OFFSET + stacked : 0);
    // Près d'un bord, le texte part du repère vers l'intérieur au lieu d'être centré (il couvrirait l'axe).
    const anchor = cx - marginLeft < 70 ? 'start' : marginLeft + plotWidth - cx < 70 ? 'end' : 'middle';
    const tx = anchor === 'start' ? cx - 6 : anchor === 'end' ? cx + 6 : cx;
    return (
      <g key={i}>
        <MarkShape mark={mark} cx={cx} cy={cy} />
        {(mark.label || mark.detail) && (
          <text className={styles.markLabel} x={tx} y={place === 'below' ? textBottom : textBottom - (mark.detail && mark.label ? LABEL_LINE : 0)} textAnchor={anchor}>
            {mark.label && <tspan x={tx}>{mark.label}</tspan>}
            {mark.detail && (
              <tspan x={tx} dy={mark.label ? LABEL_LINE : 0} className={styles.markDetail} data-tone={mark.tone}>
                {mark.detail}
              </tspan>
            )}
          </text>
        )}
      </g>
    );
  });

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
      <div className={styles.axisTitle}>
        {y.label ? `${y.label} (${y.unit})` : y.unit}
      </div>
      <div
        ref={plotRef}
        className={styles.plot}
        tabIndex={hoverable ? 0 : -1}
        role="group"
        aria-label={hoverable ? `${title}. Flèches gauche et droite pour lire les valeurs${visible.some((item) => item.action) ? ', Entrée pour ouvrir' : ''}.` : title}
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
            {hasData &&
              groups.map((group, i) => (
                <g key={group.first}>
                  {i > 0 && <line className={styles.groupEdge} x1={marginLeft + group.left} x2={marginLeft + group.left} y1={0} y2={svgHeight} />}
                  {nameFits(group) && (
                    <text className={styles.groupLabel} x={marginLeft + group.left + GROUP_LABEL_PAD} y={14}>
                      {group.label}
                    </text>
                  )}
                </g>
              ))}
            {xTicks.map((tick) => (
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
            {offScaleRows.length > 0 && (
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
            {active && <line className={styles.crosshair} x1={px(active.x)} x2={px(active.x)} y1={plotTop} y2={bottom} />}
            {drawn}
            {valueEls}
            {markEls}
            {hoverable && (
              <rect
                className={styles.hit}
                data-clickable={activeAction !== null}
                x={marginLeft}
                y={plotTop}
                width={plotWidth}
                height={bottom - plotTop}
                onPointerMove={onPointerMove}
                onPointerLeave={() => setActiveX(null)}
                onClick={activeAction?.onClick}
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
                ? { left: marginLeft + 8, top: top + 4 }
                : { right: MARGIN.right + 8, top: top + 4 }
            }
          >
            <div className={styles.tooltipTitle}>{formatX(active.x)}</div>
            {active.rows.map((row) => (
              <div key={row.id} className={styles.tooltipRow}>
                <Key tone={row.tone} />
                <strong>{formatY(row.y)}</strong>
                {visible.length > 1 && <span>{row.name}</span>}
                {row.context && <span>· {row.context}</span>}
                {row.action && <Icon name="play" size={14} />}
              </div>
            ))}
            {active.notes.length > 0 && (
              <div className={styles.tooltipRow}>
                {active.notes.map(({ row, value }) => (
                  <RowNote key={row.name} row={row} value={value} />
                ))}
              </div>
            )}
            {active.marks.map((mark, i) => (
              <div key={i} className={styles.tooltipRow}>
                {mark.description}
              </div>
            ))}
          </div>
        )}
      </div>
      {pointMeaning && hasData && <p className={styles.caption}>{pointMeaning}</p>}
      {/* Les mêmes valeurs en tableau, pour les lecteurs d'écran : l'infobulle n'est jamais le seul accès.
          Dans un bloc : seul, un tableau garde sa hauteur et allonge la page. */}
      {hasData && (
        <div className={styles.srOnly}>
          <table>
            <caption>{title}</caption>
            <thead>
              <tr>
                <th scope="col">{x.kind === 'time' ? 'Date' : x.label}</th>
                {visible.map((item) => (
                  <th key={item.id} scope="col">
                    {item.name}
                  </th>
                ))}
                {everyRow.map((row) => (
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
                    return <td key={item.id}>{point ? [formatY(point.y), point.offScale && 'hors échelle', point.note].filter(Boolean).join(', ') : ''}</td>;
                  })}
                  {everyRow.map((row) => (
                    <td key={row.name}>{row.values.find((v) => v.x === value)?.text}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {hasData && marks.length > 0 && (
        <ul className={styles.srOnly}>
          {marks.map((mark, i) => (
            <li key={i}>
              {formatX(mark.x)} : {mark.description}
            </li>
          ))}
        </ul>
      )}
    </figure>
  );
}
