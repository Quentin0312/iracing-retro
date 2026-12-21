// Graphique de ma position en course, tour par tour. Un classement se lit comme sur un podium :
// la première place est en haut. Ce n'est pas un axe inversé au sens des règles de design (temps et
// écarts toujours du plus petit en bas) : une place n'est pas une quantité, c'est un rang.
// Mêmes règles que Chart pour le reste : axes gradués et nommés, quadrillage, un point par tour,
// valeur au survol et au clavier, mêmes styles (Chart.module.css).
import { useId, useMemo, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { formatPosition } from '@/lib/format';
import { linearAxis, nearest, position } from '@/lib/scales';
import { useElementWidth } from '@/lib/useElementWidth';
import styles from './Chart.module.css';

export interface PositionPoint {
  /** 0 = la grille de départ, puis le numéro du tour (position au passage de la ligne). */
  lap: number;
  position: number;
}

export interface PositionChartProps {
  /** Titre lu par les lecteurs d'écran (la carte qui contient le graphique l'affiche déjà). */
  title: string;
  points: readonly PositionPoint[];
  /** Tour en cours dans la vidéo : un trait vertical le repère. */
  currentLap?: number | null;
  height?: number;
}

const MARGIN = { top: 10, right: 12, bottom: 26, left: 40 };
const lapName = (lap: number) => (lap === 0 ? 'Grille' : `Tour ${lap}`);

export function PositionChart({ title, points, currentLap = null, height: minHeight = 170 }: PositionChartProps) {
  const titleId = useId();
  const [plotRef, width] = useElementWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const laps = useMemo(() => points.map((p) => p.lap), [points]);

  const plotWidth = Math.max(0, width - MARGIN.left - MARGIN.right);
  const values = useMemo(() => points.map((p) => p.position), [points]);
  const worst = Math.max(0, ...values);
  // P1 toujours en haut, une graduation par place (au moins 16 px chacune) : on lit P3 sans deviner.
  // Le graphique grandit jusqu'à 20 places ; au-delà, des graduations rondes.
  const perPlace = values.length > 0 && worst <= 20;
  const height = perPlace ? Math.max(minHeight, (worst + 1) * 16) : minHeight;
  const bottom = MARGIN.top + height;
  const yAxis = useMemo(() => {
    if (perPlace) {
      const ticks = Array.from({ length: worst }, (_, i) => ({ value: i + 1, label: formatPosition(i + 1) }));
      // Une demi-place de marge en haut et en bas : P1 et la dernière place ne collent pas au bord.
      return { domain: [0.5, worst + 0.5] as [number, number], ticks };
    }
    const axis = linearAxis(values, (v) => formatPosition(v), { integer: true, tickCount: 4 });
    // Pas de place 0 : l'axe commence à P1 au plus haut.
    return { ...axis, domain: [Math.max(1, axis.domain[0]), axis.domain[1]] as [number, number], ticks: axis.ticks.filter((t) => t.value >= 1) };
  }, [values, perPlace, worst]);
  const xAxis = useMemo(() => {
    const first = laps[0] ?? 0;
    const last = laps.at(-1) ?? 1;
    // Chaque tour gradué s'il y a la place (une course de 7 tours), sinon des graduations rondes.
    const every = laps.length > 0 && plotWidth / laps.length >= 26;
    const axis = every
      ? { ticks: laps.map((v) => ({ value: v, label: v === 0 ? 'Grille' : String(v) })) }
      : linearAxis(laps, (v) => (v === 0 ? 'Grille' : String(v)), { integer: true, tickCount: Math.max(2, Math.floor(plotWidth / 48)) });
    const ticks = axis.ticks.filter((t) => t.value >= first && t.value <= last);
    if (ticks[0]?.value !== first) ticks.unshift({ value: first, label: first === 0 ? 'Grille' : String(first) });
    const pad = (last - first) * 0.03 || 0.5;
    return { domain: [first - pad, last + pad] as [number, number], ticks };
  }, [laps, plotWidth]);

  const px = (lap: number) => position(lap, xAxis.domain, [MARGIN.left, MARGIN.left + plotWidth]);
  // Rang : la première place en haut.
  const py = (rank: number) => position(rank, yAxis.domain, [MARGIN.top, bottom]);

  const onPointerMove = (event: PointerEvent<SVGRectElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const ratio = box.width > 0 ? (event.clientX - box.left) / box.width : 0;
    setActive(nearest(laps, xAxis.domain[0] + ratio * (xAxis.domain[1] - xAxis.domain[0])));
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') {
      setActive(null);
      return;
    }
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    const index = active === null ? -1 : laps.indexOf(active);
    const next = event.key === 'ArrowRight' ? Math.min(laps.length - 1, index + 1) : index === -1 ? laps.length - 1 : Math.max(0, index - 1);
    setActive(laps[next] ?? null);
  };

  const shown = active === null ? null : points.find((p) => p.lap === active);
  const tooltipOnLeft = shown !== null && shown !== undefined && px(shown.lap) > MARGIN.left + plotWidth / 2;
  return (
    <figure className={styles.figure} aria-labelledby={titleId}>
      <figcaption id={titleId} className={styles.srOnly}>
        {title}
      </figcaption>
      <div className={styles.axisTitle}>Position</div>
      <div
        ref={plotRef}
        className={styles.plot}
        tabIndex={points.length > 0 ? 0 : -1}
        role="group"
        aria-label={`${title}. Flèches gauche et droite pour lire les valeurs.`}
        onKeyDown={onKeyDown}
        onBlur={() => setActive(null)}
      >
        {width > 0 && (
          <svg width={width} height={bottom + MARGIN.bottom + 18} role="img" aria-labelledby={titleId}>
            {yAxis.ticks.map((tick) => (
              <g key={tick.value}>
                <line className={styles.grid} x1={MARGIN.left} x2={MARGIN.left + plotWidth} y1={py(tick.value)} y2={py(tick.value)} />
                <text className={styles.yTick} x={MARGIN.left - 8} y={py(tick.value)} dy="0.35em" textAnchor="end">
                  {tick.label}
                </text>
              </g>
            ))}
            {xAxis.ticks.map((tick) => (
              <g key={tick.value}>
                <line className={styles.grid} x1={px(tick.value)} x2={px(tick.value)} y1={MARGIN.top} y2={bottom} />
                <text className={styles.xTick} x={px(tick.value)} y={bottom + 17} textAnchor="middle">
                  {tick.label}
                </text>
              </g>
            ))}
            <line className={styles.axis} x1={MARGIN.left} x2={MARGIN.left} y1={MARGIN.top} y2={bottom} />
            <line className={styles.axis} x1={MARGIN.left} x2={MARGIN.left + plotWidth} y1={bottom} y2={bottom} />
            <text className={styles.xTitle} x={MARGIN.left + plotWidth / 2} y={bottom + 36} textAnchor="middle">
              Tour
            </text>
            {currentLap !== null && (
              <line className={styles.reference} x1={px(currentLap)} x2={px(currentLap)} y1={MARGIN.top} y2={bottom} />
            )}
            {shown && <line className={styles.crosshair} x1={px(shown.lap)} x2={px(shown.lap)} y1={MARGIN.top} y2={bottom} />}
            <g data-tone="main">
              {points.length > 1 && (
                <polyline className={styles.line} points={points.map((p) => `${px(p.lap)},${py(p.position)}`).join(' ')} />
              )}
              {points.map((p) => (
                <circle key={p.lap} className={styles.point} cx={px(p.lap)} cy={py(p.position)} r={p.lap === active ? 6 : 4} />
              ))}
            </g>
            <rect
              className={styles.hit}
              x={MARGIN.left}
              y={MARGIN.top}
              width={plotWidth}
              height={height}
              onPointerMove={onPointerMove}
              onPointerLeave={() => setActive(null)}
            />
          </svg>
        )}
        {shown && (
          <div
            className={styles.tooltip}
            role="status"
            style={tooltipOnLeft ? { left: MARGIN.left + 8, top: MARGIN.top + 4 } : { right: MARGIN.right + 8, top: MARGIN.top + 4 }}
          >
            <div className={styles.tooltipTitle}>{lapName(shown.lap)}</div>
            <div className={styles.tooltipRow}>
              <strong>{formatPosition(shown.position)}</strong>
            </div>
          </div>
        )}
      </div>
      <table className={styles.srOnly}>
        <caption>{title}</caption>
        <thead>
          <tr>
            <th scope="col">Tour</th>
            <th scope="col">Position</th>
          </tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.lap}>
              <th scope="row">{lapName(p.lap)}</th>
              <td>{formatPosition(p.position)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
