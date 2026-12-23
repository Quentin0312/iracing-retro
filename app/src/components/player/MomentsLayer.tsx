// Calque « Mes moments », en bas de l'image : ma place au fil de la course, mes actions posées sur la courbe, mes
// batailles en barres dessous. Tout tombe à l'aplomb de la barre de lecture ; un clic y amène la vidéo.
// Il réunit la frise, le graphique de ma position et le bandeau d'avant (demande de Quentin du 22/12).
import { memo, useId, useMemo, useState, type MouseEvent } from 'react';
import { BATTLE_HEIGHT, layoutBand, MARK_SIZE, markWidth, momentAt, placeAt, type BandLayout, type BandMoment, type BandPlaces } from '@/lib/player/momentsBand';
import { usePlayer, usePlayerTime } from '@/lib/player/playerContext';
import { momentsInRanges, playlistPosition, rangesPlaced } from '@/lib/player/playlist';
import { formatNumber } from '@/lib/format';
import { useElementWidth } from '@/lib/useElementWidth';
import { MomentShape } from '../MomentShape';
import styles from './MomentsLayer.module.css';

export interface MomentsLayerProps {
  /** Mes moments ; liste stable. */
  moments: readonly BandMoment[];
  /** Ma place à chaque instant ; objet stable. */
  places: BandPlaces;
}

export function MomentsLayer({ moments, places }: MomentsLayerProps) {
  const { segments, duration, chapters, controls } = usePlayer();
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hovered, setHovered] = useState<string | null>(null);
  const layout = useMemo(() => layoutBand(moments, places, segments, width), [moments, places, segments, width]);
  const laps = useMemo(
    () => chapters.flatMap((c) => {
      const p = playlistPosition(segments, c.at);
      return p === null || p <= 0 ? [] : [(p / Math.max(1, duration)) * width];
    }),
    [chapters, segments, duration, width],
  );
  // À côté d'un moment, la vidéo va à cet endroit, comme sur la barre de lecture.
  const onClick = (event: MouseEvent<HTMLDivElement>) => {
    if ((event.target as Element).closest('button')) return;
    const left = event.clientX - event.currentTarget.getBoundingClientRect().left;
    controls.goToPosition((left / Math.max(1, width)) * duration);
  };
  return (
    <div className={styles.layer} role="group" aria-label="Mes moments sur la vidéo">
      <Caption moments={moments} hovered={hovered} />
      <div ref={ref} className={styles.plot} style={{ height: layout.height }} onClick={onClick}>
        <Band layout={layout} laps={laps} width={width} onHover={setHovered} />
        <Cursor layout={layout} places={places} width={width} />
      </div>
    </div>
  );
}

/** Ce qui ne suit pas la vidéo : dessiné une fois, pas à chaque image. */
const Band = memo(function Band({ layout, laps, width, onHover }: { layout: BandLayout; laps: readonly number[]; width: number; onHover: (label: string | null) => void }) {
  const { segments, duration, only, playMoment } = usePlayer();
  const clip = useId();
  // Les moments forts seuls : ce qu'ils montrent reste net, le reste s'efface sans bouger. Une bataille dure plus
  // longtemps qu'eux : elle se regarde en entier, dans la course entière.
  const scale = width / Math.max(1, duration);
  const kept = only && rangesPlaced(only, segments).map(({ start, length }) => ({ x: start * scale, width: length * scale }));
  const hover = (label: string) => ({
    'aria-label': label,
    onPointerEnter: () => onHover(label),
    onPointerLeave: () => onHover(null),
    onFocus: () => onHover(label),
    onBlur: () => onHover(null),
  });
  return (
    <>
      {layout.rows.filter((r) => r.label).map((r) => (
        <span key={r.place} className={styles.place} style={{ top: r.y }}>
          {formatNumber(r.place)}
        </span>
      ))}
      <svg className={styles.graph} data-highlights-only={only !== null} width={width} height={layout.height} aria-hidden="true">
        {layout.rows.map((r) => (
          <line key={r.place} className={styles.grid} x1={0} x2={width} y1={r.y} y2={r.y} />
        ))}
        {laps.map((x, i) => (
          <line key={i} className={styles.lap} x1={x} x2={x} y1={0} y2={layout.height} />
        ))}
        {kept?.map((r) => <rect key={r.x} className={styles.kept} x={r.x} width={r.width} y={0} height={layout.height} />)}
        <path className={styles.line} d={layout.path} data-skipped={kept !== null} />
        {kept && (
          <>
            <clipPath id={clip}>
              {kept.map((r) => <rect key={r.x} x={r.x} width={r.width} y={0} height={layout.height} />)}
            </clipPath>
            <path className={styles.line} d={layout.path} clipPath={`url(#${clip})`} />
          </>
        )}
      </svg>
      {layout.battles.map((b) => (
        <button key={b.id} type="button" className={styles.battle} data-skipped={only !== null} style={{ left: b.x, top: b.y, width: b.width, height: BATTLE_HEIGHT }} onClick={() => playMoment(b.moment)} {...hover(b.moment.label)}>
          {b.named && b.moment.opponent}
        </button>
      ))}
      {layout.marks.map((mark) => {
        const [first] = mark.members;
        if (!first) return null;
        const size = markWidth(mark.members.length);
        return (
          <button
            key={mark.id}
            type="button"
            className={styles.mark}
            data-skipped={only !== null && momentsInRanges(mark.members, only).length === 0}
            style={{ left: mark.x - size / 2, top: mark.y - MARK_SIZE / 2, width: size, height: MARK_SIZE }}
            onClick={() => playMoment(first)}
            {...hover(mark.members.map((m) => m.label).join(' ; '))}
          >
            <MomentShape kind={mark.kind} />
            {mark.members.length > 1 && <span className={styles.count}>{mark.members.length}</span>}
          </button>
        );
      })}
    </>
  );
});

/** L'instant montré : un trait, et mon point sur la courbe. */
function Cursor({ layout, places, width }: { layout: BandLayout; places: BandPlaces; width: number }) {
  const { duration } = usePlayer();
  const { now, position } = usePlayerTime();
  const place = now === null ? null : placeAt(places, now);
  const y = layout.rows.find((r) => r.place === place)?.y;
  return (
    <div className={styles.now} style={{ left: (position / Math.max(1, duration)) * width }}>
      {y !== undefined && <span className={styles.dot} style={{ top: y }} />}
    </div>
  );
}

/** Le moment sous la souris, sinon l'action que montre la vidéo. */
function Caption({ moments, hovered }: { moments: readonly BandMoment[]; hovered: string | null }) {
  const { now } = usePlayerTime();
  const text = hovered ?? (now === null ? null : momentAt(moments, now)?.title);
  return text ? <span className={styles.caption}>{text}</span> : null;
}
