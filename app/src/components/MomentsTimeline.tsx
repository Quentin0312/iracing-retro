// Frise « Mes moments » (variante C de la maquette validée) : la course de gauche à droite, mes
// actions en marques en haut, puis une ligne de batailles par adversaire, son nom en tête de ligne.
// La frise défile en largeur (on ne voit pas toute la course d'un coup, retour de Quentin du 19/12),
// les noms restent en place, et elle suit la vidéo.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { formatPosition } from '@/lib/format';
import { assignLanes, groupMarks, type MomentKind } from '@/lib/race';
import { useElementWidth } from '@/lib/useElementWidth';
import { MomentShape } from './MomentShape';
import styles from './MomentsTimeline.module.css';

export interface TimelineItem {
  id: string;
  kind: MomentKind;
  /** Type de moment d'origine, pour la légende des moments rares. */
  type?: string;
  /** Secondes de session. Une marque se place à `at`, une barre va de `start` à `end`. */
  at: number;
  start: number;
  end: number;
  /** Ce que dit la marque au survol et aux lecteurs d'écran (« Je dépasse Søren Holm, P3 à P2, tour 4 »). */
  label: string;
  /** Adversaire d'une bataille : une ligne par adversaire, à son nom. */
  opponent?: string;
}

interface Mark extends TimelineItem {
  members: TimelineItem[];
}

export interface TimelineTick {
  at: number;
  label: string;
}

/** Ma place au fil de la course, à pas fixe (une valeur par `step` secondes depuis `start`). */
export interface TimelinePositions {
  start: number;
  step: number;
  values: readonly (number | null)[];
  /** Nombre de partants : la dernière place de l'axe. */
  total: number;
}

export interface MomentsTimelineProps {
  items: readonly TimelineItem[];
  /** Un repère par tour (« Départ », « Tour 2 »…). */
  ticks: readonly TimelineTick[];
  range: readonly [number, number];
  /** Instant montré par la vidéo : un trait le suit. */
  now?: number | null;
  selected?: string | null;
  onSelect: (item: TimelineItem) => void;
  /** Nom d'une marque qui en réunit plusieurs du même genre (« 4 pilotes me dépassent, tour 5 »). */
  groupLabel?: (items: readonly TimelineItem[]) => string;
  /** Ma place en continu, sous les batailles, sur le même axe de temps : elle change au moment du dépassement. */
  positions?: TimelinePositions;
  /** Repère d'instant lisible au survol de la courbe de position (« tour 3 »). */
  describeTime?: (t: number) => string;
  /** Un clic ailleurs que sur un moment amène la vidéo à cet instant (secondes de session). */
  onPickTime?: (t: number) => void;
}

const PX_PER_S = 1; // une course de 25 min fait 1 500 px : la frise défile, une course courte tient presque
const MARK = 26;
const ROW = 28;
const BAR_ROW = 24;
const END_SPACE = 64;
const COUNT_WIDTH = 18;
const BAR_MIN = 6;

export function MomentsTimeline({ items, ticks, range, now = null, selected = null, onSelect, groupLabel, positions, describeTime, onPickTime }: MomentsTimelineProps) {
  const [boxRef, width] = useElementWidth<HTMLDivElement>();
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [t0, t1] = range;
  const inner = Math.max(width, (t1 - t0) * PX_PER_S + END_SPACE);
  // Une marge à droite garde lisible le dernier repère (« Arrivée »).
  const x = (t: number) => ((t - t0) / Math.max(1, t1 - t0)) * (inner - END_SPACE);

  const layout = useMemo(() => {
    // Plusieurs actions du même genre en une ou deux secondes (quatre pilotes qui me dépassent pendant
    // mon incident) forment une seule marque, avec leur nombre ; le survol les nomme toutes.
    const marks: Mark[] = groupMarks(
      items.filter((i) => i.kind !== 'battle'),
      x,
      MARK,
    );
    const bars = items.filter((i) => i.kind === 'battle');
    const markWidth = (m: Mark) => MARK + (m.members.length > 1 ? COUNT_WIDTH : 0);
    // Deux marques de genres différents trop proches passent sur une autre rangée.
    const markLanes = assignLanes(marks.map((m) => ({ start: x(m.at) - MARK / 2, end: x(m.at) - MARK / 2 + markWidth(m) })), 2);
    // Une ligne par adversaire, dans l'ordre de la première bataille.
    const opponents: string[] = [];
    for (const bar of [...bars].sort((a, b) => a.start - b.start)) {
      const who = bar.opponent ?? '';
      if (!opponents.includes(who)) opponents.push(who);
    }
    const markRows = Math.max(1, ...markLanes.map((l) => l + 1));
    return { marks, bars, markLanes, opponents, markRows, markWidth };
    // x dépend de inner, t0 et t1, déjà dans la liste
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, inner, t0, t1]);

  const marksTop = 4;
  const barsTop = marksTop + layout.markRows * ROW + 8;
  const battlesEnd = barsTop + layout.opponents.length * BAR_ROW + (layout.opponents.length > 0 ? 4 : 0);
  // Ma place : une ligne par place, P1 en haut (comme un classement), au plus 220 px de haut.
  const places = positions ? Math.max(1, positions.total, ...positions.values.map((v) => v ?? 0)) : 0;
  const placeH = places > 0 ? Math.max(8, Math.min(14, 220 / places)) : 0;
  // Une place sur deux au-delà de 10 voitures : les graduations restent lisibles.
  const labelEvery = Math.max(places > 10 ? 2 : 1, placeH > 0 ? Math.ceil(13 / placeH) : 1);
  const posTop = battlesEnd + (positions ? 22 : 0);
  const axisTop = posTop + places * placeH + (positions ? 6 : 0);
  const height = axisTop + 20;
  const py = (place: number) => posTop + (place - 0.5) * placeH;
  const posPath = useMemo(() => {
    if (!positions) return { d: '', dots: [] as { t: number; place: number }[] };
    let d = '';
    let last: number | null = null;
    const dots: { t: number; place: number }[] = [];
    positions.values.forEach((v, i) => {
      const t = positions.start + i * positions.step;
      if (v == null) {
        last = null;
        return;
      }
      if (last === null) {
        d += `M${x(t).toFixed(1)} ${py(v).toFixed(1)}`;
        dots.push({ t, place: v });
      } else if (v !== last) {
        d += `H${x(t).toFixed(1)}V${py(v).toFixed(1)}`;
        dots.push({ t, place: v });
      } else {
        d += `H${x(t).toFixed(1)}`;
      }
      last = v;
    });
    return { d, dots };
    // x et py dépendent de inner, t0, t1, posTop et placeH
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [positions, inner, t0, t1, posTop, placeH]);
  const [hover, setHover] = useState<{ t: number; place: number } | null>(null);
  const onHover = (offsetX: number) => {
    if (!positions) return;
    const t = t0 + (offsetX / Math.max(1, inner - END_SPACE)) * (t1 - t0);
    const i = Math.round((t - positions.start) / positions.step);
    const v = positions.values[Math.max(0, Math.min(positions.values.length - 1, i))];
    setHover(v == null ? null : { t, place: v });
  };
  // La colonne des noms prend la largeur du plus long (12 px, Inter : environ 7 px par lettre).
  const gutter = Math.min(240, Math.max(96, ...layout.opponents.map((who) => who.length * 7 + 16)));
  const rowOf = (bar: TimelineItem) => Math.max(0, layout.opponents.indexOf(bar.opponent ?? ''));

  // Tant que la frise continue à droite, un fondu au bord le montre.
  const [more, setMore] = useState(false);
  const updateMore = useCallback(() => {
    const box = scrollRef.current;
    if (box) setMore(box.scrollLeft + box.clientWidth < box.scrollWidth - 2);
  }, []);
  useEffect(updateMore, [updateMore, inner, width]);

  // La frise suit la vidéo : si le trait sort de la partie visible, elle défile pour le montrer.
  useEffect(() => {
    const box = scrollRef.current;
    if (!box || now === null) return;
    const pos = x(now);
    if (pos < box.scrollLeft + 20 || pos > box.scrollLeft + box.clientWidth - 20) {
      box.scrollTo({ left: Math.max(0, pos - box.clientWidth * 0.3) });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [now, inner]);

  return (
    <div className={styles.box}>
      {/* Les noms des lignes restent en place pendant que la frise défile. */}
      <div className={styles.gutter} style={{ height, width: gutter }} aria-hidden="true">
        <span className={styles.rowLabel} style={{ top: marksTop, height: layout.markRows * ROW }}>
          Mes actions
        </span>
        {layout.opponents.map((who, i) => (
          <span key={who} className={styles.rowLabel} style={{ top: barsTop + i * BAR_ROW, height: BAR_ROW }} title={who}>
            {who}
          </span>
        ))}
        {positions && (
          <>
            <span className={styles.rowLabel} style={{ top: posTop - 20, height: 18 }}>
              Ma position
            </span>
            {Array.from({ length: places }, (_, i) => i + 1)
              .filter((place) => place === 1 || (place - 1) % labelEvery === 0)
              .map((place) => (
                <span key={place} className={styles.placeTick} style={{ top: py(place) - 7 }}>
                  {formatPosition(place)}
                </span>
              ))}
          </>
        )}
      </div>
      <div ref={boxRef} className={styles.track}>
        <div className={styles.fade} data-visible={more} style={{ height }} />
        <div
          ref={scrollRef}
          onScroll={updateMore}
          className={styles.scroll}
          tabIndex={0}
          role="region"
          aria-label="Frise de la course, défile en largeur"
        >
          <div
            className={styles.inner}
            style={{ width: inner, height }}
            data-pickable={onPickTime ? true : undefined}
            onClick={(event) => {
              // Les moments sont des boutons : leur clic garde son sens (début du moment).
              if (!onPickTime || (event.target as Element).closest('button')) return;
              const left = event.clientX - event.currentTarget.getBoundingClientRect().left;
              const t = t0 + (left / Math.max(1, inner - END_SPACE)) * (t1 - t0);
              onPickTime(Math.min(t1, Math.max(t0, t)));
            }}
          >
            {ticks.map((tick) => (
              <div key={tick.at} className={styles.tick} style={{ left: x(tick.at), height: axisTop }}>
                <span className={styles.tickLabel} style={{ top: axisTop + 2 }}>
                  {tick.label}
                </span>
              </div>
            ))}
            {layout.opponents.map((who, i) => (
              <div key={who} className={styles.rowLine} style={{ top: barsTop + i * BAR_ROW + BAR_ROW / 2 }} />
            ))}
            {positions && (
              <svg
                className={styles.positions}
                style={{ top: posTop, height: places * placeH }}
                width={inner}
                height={places * placeH}
                viewBox={`0 ${posTop} ${inner} ${places * placeH}`}
                role="img"
                aria-label="Ma position au fil de la course"
                onMouseMove={(event) => onHover(event.nativeEvent.offsetX)}
                onMouseLeave={() => setHover(null)}
              >
                {Array.from({ length: places }, (_, i) => (
                  <line key={i} className={styles.placeLine} x1={0} x2={inner} y1={py(i + 1)} y2={py(i + 1)} />
                ))}
                <path className={styles.positionPath} d={posPath.d} />
                {posPath.dots.map((dot) => (
                  <circle key={dot.t} className={styles.positionDot} cx={x(dot.t)} cy={py(dot.place)} r={3} />
                ))}
                {hover && <circle className={styles.positionHover} cx={x(hover.t)} cy={py(hover.place)} r={4.5} />}
              </svg>
            )}
            {hover && (
              <span className={styles.positionReadout} style={{ left: x(hover.t) + 8, top: py(hover.place) - 24 }}>
                {formatPosition(hover.place)}
                {describeTime ? `, ${describeTime(hover.t)}` : ''}
              </span>
            )}
            <div className={styles.axis} style={{ top: axisTop }} />
            {/* Le trait de l'instant passe sous les marques. */}
            {now !== null && now >= t0 && now <= t1 && <div className={styles.now} style={{ left: x(now), height: axisTop }} />}
            {layout.marks.map((mark, i) => {
              const label =
                mark.members.length > 1 && groupLabel
                  ? `${groupLabel(mark.members)} : ${mark.members.map((m) => m.label).join(' ; ')}`
                  : mark.members.map((m) => m.label).join(' ; ');
              const isSelected = mark.members.some((m) => m.id === selected);
              return (
                <button
                  key={mark.id}
                  type="button"
                  className={styles.mark}
                  data-kind={mark.kind}
                  data-selected={isSelected}
                  style={{ left: x(mark.at) - MARK / 2, top: marksTop + (layout.markLanes[i] ?? 0) * ROW, width: layout.markWidth(mark) }}
                  title={label}
                  aria-label={label}
                  aria-pressed={isSelected}
                  onClick={() => onSelect(mark.members[0] ?? mark)}
                >
                  <MomentShape kind={mark.kind} />
                  {mark.members.length > 1 && <span className={styles.count}>{mark.members.length}</span>}
                </button>
              );
            })}
            {layout.bars.map((bar) => (
              // La barre garde la vraie durée de la bataille, sur la ligne de l'adversaire.
              <button
                key={bar.id}
                type="button"
                className={styles.bar}
                data-selected={bar.id === selected}
                style={{
                  left: x(bar.start),
                  top: barsTop + rowOf(bar) * BAR_ROW + (BAR_ROW - 14) / 2,
                  width: Math.max(x(bar.end) - x(bar.start), BAR_MIN),
                }}
                title={bar.label}
                aria-label={bar.label}
                aria-pressed={bar.id === selected}
                onClick={() => onSelect(bar)}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
