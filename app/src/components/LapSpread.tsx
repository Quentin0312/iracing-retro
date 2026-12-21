// Régularité : mes tours en points (les tours pas propres en rouge) sur une échelle de temps (règle de la spec : pas de « ± »
// abstrait). Reprise de la régularité de l'Accueil de la maquette : un point par tour, le meilleur
// tour en violet, le tour théorique en losange bleu, ma moyenne en pointillés et la zone à moins de
// `band` secondes de ma moyenne. Les tours trop proches pour tenir côte à côte s'empilent.
// Le temps de chaque tour est écrit au-dessus de son point (s'ils tiennent tous sans se toucher) ;
// l'axe garde peu de graduations, avec son unité.
// Un tour anormalement lent (`splitSlowLaps`) n'étire pas l'échelle : l'axe s'arrête, coupé, et ce tour
// est posé après la coupure, « hors échelle », avec son temps toujours écrit.
import { useState, type KeyboardEvent, type PointerEvent } from 'react';
import { linearAxis, position, splitSlowLaps } from '@/lib/scales';
import { useElementWidth } from '@/lib/useElementWidth';
import styles from './LapSpread.module.css';

export interface LapSpreadLap {
  n: number;
  time: number;
  best?: boolean;
  /** Tour propre (par défaut). Les autres sont en rouge et ne comptent pas dans la moyenne. */
  clean?: boolean;
  /** Pourquoi le tour n'est pas propre (« sortie de piste »), lu au survol. */
  note?: string;
}

export interface LapSpreadProps {
  laps: readonly LapSpreadLap[];
  /** Tour théorique (mes meilleurs secteurs réunis), dessiné en losange. */
  theoretical?: number | null;
  /** Demi-largeur de la zone autour de ma moyenne, en secondes. */
  band?: number;
  /** Écriture d'un temps au tour : graduations (`digits` 1) et valeurs (3). */
  format: (seconds: number, digits: 1 | 3) => string;
  /** Description pour les lecteurs d'écran. */
  label: string;
  /** Ce que mesure l'axe, avec son unité (« Temps au tour (min:s) »). Les valeurs clés (moyenne, meilleur tour) vont dans la légende de la carte. */
  axisLabel: string;
}

const MARGIN = { left: 28, right: 28, top: 22, bottom: 24 }; // en haut : la place des temps écrits
const RADIUS = 5;
const ROW = 12; // décalage vertical entre deux points empilés
const PLOT = 54; // hauteur de la zone des points
const OFF_SCALE = 156; // largeur de la zone « hors échelle », à droite de la coupure
const OFF_ROW = 16; // hauteur d'un tour hors échelle : son point, et son temps à côté
const VALUE_CHAR = 7.2; // largeur d'un caractère d'une valeur (police à chasse fixe, petite taille)

/** Les valeurs tiennent côte à côte sous leurs points, sans se toucher. */
export function valuesFit(xs: readonly number[], labels: readonly string[]): boolean {
  const width = (i: number) => (labels[i]?.length ?? 0) * VALUE_CHAR + 6;
  return xs.every((x, i) => i === 0 || x - (xs[i - 1] ?? 0) >= (width(i) + width(i - 1)) / 2);
}

/** Empile les points trop proches : chacun prend la première rangée libre à sa hauteur. */
export function stackDots(xs: readonly number[], gap: number): number[] {
  const rows: number[] = [];
  return xs.map((x) => {
    let row = 0;
    while (rows[row] !== undefined && x - (rows[row] ?? 0) < gap) row++;
    rows[row] = x;
    return row;
  });
}

export function LapSpread({ laps, theoretical = null, band = 0.3, format, label, axisLabel }: LapSpreadProps) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const sorted = [...laps].sort((a, b) => a.time - b.time);
  const clean = sorted.filter((lap) => lap.clean !== false);
  const mean = clean.length > 0 ? clean.reduce((sum, lap) => sum + lap.time, 0) / clean.length : null;
  const { kept, slow } = splitSlowLaps(sorted);
  // L'échelle couvre aussi la zone autour de ma moyenne, pour qu'elle ne déborde jamais du tracé.
  const values = [
    ...kept.map((lap) => lap.time),
    ...(theoretical != null ? [theoretical] : []),
    ...(mean !== null ? [mean - band, mean + band] : []),
  ];
  // Peu de graduations, toujours le même nombre : les temps sont écrits sur les points.
  const axis = linearAxis(values, (v) => format(v, 1), { tickCount: 3 });
  const x0 = MARGIN.left;
  const x1 = Math.max(x0 + 1, width - MARGIN.right - (slow.length > 0 ? OFF_SCALE : 0));
  const offX = x1 + 30; // les points hors échelle, après la coupure de l'axe
  const px = (v: number) => position(v, axis.domain, [x0, x1]);
  const rows = stackDots(kept.map((lap) => px(lap.time)), 2 * RADIUS + 2);
  const depth = Math.max(0, ...rows);
  const plot = Math.max(PLOT + depth * ROW, slow.length * OFF_ROW + 12);
  const base = MARGIN.top + plot / 2 + (depth * ROW) / 2;
  const height = MARGIN.top + plot + MARGIN.bottom;
  const onScale = kept.map((lap, i) => ({ ...lap, x: px(lap.time), y: base - (rows[i] ?? 0) * ROW }));
  const offScale = slow.map((lap, i) => ({ ...lap, x: offX, y: (slow.length === 1 ? base : MARGIN.top + plot / 2) + (i - (slow.length - 1) / 2) * OFF_ROW }));
  const dots = [...onScale, ...offScale];
  const current = dots.find((dot) => dot.n === active) ?? null;
  // Chaque point de l'échelle porte son temps, le tour théorique compris, de gauche à droite.
  const written = [
    ...onScale.map((dot) => ({ key: `t${dot.n}`, x: dot.x, y: dot.y, text: format(dot.time, 3) })),
    ...(theoretical != null ? [{ key: 'theoretical', x: px(theoretical), y: base, text: format(theoretical, 3) }] : []),
  ].sort((a, b) => a.x - b.x);
  const showValues = valuesFit(
    written.map((w) => w.x),
    written.map((w) => w.text),
  );

  const onPointerMove = (event: PointerEvent<SVGRectElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - bounds.left + x0;
    const y = event.clientY - bounds.top;
    // Le point le plus proche en largeur ; entre deux points empilés, celui à la hauteur du pointeur.
    const distance = (dot: { x: number; y: number }) => Math.abs(dot.x - x) + Math.abs(dot.y - y) / 1000;
    const closest = dots.reduce<(typeof dots)[number] | null>((a, b) => (a && distance(a) <= distance(b) ? a : b), null);
    setActive(closest?.n ?? null);
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') setActive(null);
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    const index = dots.findIndex((dot) => dot.n === active);
    const next = event.key === 'ArrowRight' ? Math.min(dots.length - 1, index + 1) : index <= 0 ? 0 : index - 1;
    setActive(dots[index === -1 && event.key === 'ArrowLeft' ? dots.length - 1 : next]?.n ?? null);
  };

  return (
    <div className={styles.figure}>
      <div className={styles.axisTitle}>{axisLabel}</div>
    <div
      ref={ref}
      className={styles.plot}
      tabIndex={dots.length > 0 ? 0 : -1}
      role="group"
      aria-label={`${label}. Flèches gauche et droite pour lire chaque tour.`}
      onKeyDown={onKeyDown}
      onBlur={() => setActive(null)}
    >
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={label}>
          {mean !== null && (
            <rect
              className={styles.band}
              x={px(mean - band)}
              y={MARGIN.top + 4}
              width={Math.max(0, px(mean + band) - px(mean - band))}
              height={height - MARGIN.top - MARGIN.bottom - 8}
              rx={6}
            />
          )}
          {axis.ticks.map((tick) => (
            <g key={tick.value}>
              <line className={styles.grid} x1={px(tick.value)} x2={px(tick.value)} y1={MARGIN.top} y2={height - MARGIN.bottom} />
              <text className={styles.tick} x={px(tick.value)} y={height - 6} textAnchor="middle">
                {tick.label}
              </text>
            </g>
          ))}
          {mean !== null && <line className={styles.mean} x1={px(mean)} x2={px(mean)} y1={MARGIN.top} y2={height - MARGIN.bottom} />}
          {theoretical != null && (
            <path
              className={styles.theoretical}
              d={`M${px(theoretical)} ${base - 7}L${px(theoretical) + 7} ${base}L${px(theoretical)} ${base + 7}L${px(theoretical) - 7} ${base}Z`}
            />
          )}
          {dots.map((dot) => (
            <circle
              key={dot.n}
              className={dot.best ? styles.best : dot.clean === false ? styles.disturbed : styles.dot}
              cx={dot.x}
              cy={dot.y}
              r={dot.n === active ? RADIUS + 2 : dot.best ? RADIUS + 1.5 : RADIUS}
            />
          ))}
          {showValues &&
            written.map((w) => (
              <text key={w.key} className={styles.value} x={w.x} y={w.y - RADIUS - 8} textAnchor="middle">
                {w.text}
              </text>
            ))}
          {slow.length > 0 && (
            <g>
              <path
                className={styles.break}
                d={`M${x1 + 8} ${height - MARGIN.bottom + 4}l6 -${plot + 8}M${x1 + 13} ${height - MARGIN.bottom + 4}l6 -${plot + 8}`}
              />
              <text className={styles.offName} x={offX + 12} y={height - 6}>
                plus lent, hors échelle
              </text>
              {offScale.map((dot) => (
                <text key={dot.n} className={styles.value} x={dot.x + 12} y={dot.y + 4}>
                  <tspan className={styles.offName}>tour {dot.n}</tspan>
                  <tspan x={dot.x + 62}>{format(dot.time, 3)}</tspan>
                </text>
              ))}
            </g>
          )}
          <rect
            className={styles.hit}
            x={x0}
            y={0}
            width={Math.max(1, (slow.length > 0 ? width : x1) - x0)}
            height={height}
            onPointerMove={onPointerMove}
            onPointerLeave={() => setActive(null)}
          />
        </svg>
      )}
      {current && (
        <div className={styles.tooltip} role="status" style={current.x > width / 2 ? { left: 8 } : { right: 8 }}>
          Tour {current.n} : <strong>{format(current.time, 3)}</strong>
          {current.best ? ' (meilleur tour)' : ''}
          {current.clean === false ? ` (pas propre${current.note ? ` : ${current.note}` : ''})` : ''}
        </div>
      )}
      <ul className={styles.srOnly}>
        {sorted.map((lap) => (
          <li key={lap.n}>
            Tour {lap.n} : {format(lap.time, 3)}
            {slow.includes(lap) ? ', hors échelle' : ''}
            {lap.best ? ', meilleur tour' : ''}
            {lap.clean === false ? `, pas propre${lap.note ? ` : ${lap.note}` : ''}` : ''}
          </li>
        ))}
        {theoretical != null && <li>Tour théorique : {format(theoretical, 3)}</li>}
        {mean !== null && <li>Moyenne : {format(mean, 3)}</li>}
      </ul>
    </div>
    </div>
  );
}
