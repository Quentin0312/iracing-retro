// Bandeau « Mes moments » posé en bas de la vidéo (décision de Quentin du 20/12, option A) : les mêmes
// marques que la frise, sur une seule ligne calée sur la barre de lecture, pour voir où sont les
// moments sans quitter la vidéo des yeux. Toute la vidéo y tient, sans défilement : en Résumé, chaque
// marque tombe sur son clip ; en Course entière, à son instant. Les batailles sont une fine ligne
// grise sous les marques, sans nom (le survol le donne) : le détail reste dans la grande frise.
import { useMemo } from 'react';
import { playlistDuration, playlistPosition, playlistTime, type VideoSegment } from '@/lib/player/playlist';
import { assignLanes, groupMarks } from '@/lib/race';
import { useElementWidth } from '@/lib/useElementWidth';
import { MomentShape } from '../MomentShape';
import type { TimelineItem } from '../MomentsTimeline';
import styles from './MomentsStrip.module.css';

export interface MomentsStripProps {
  items: readonly TimelineItem[];
  /** Les morceaux lus par le lecteur : ils donnent l'échelle du bandeau. */
  segments: readonly VideoSegment[];
  /** Position de la vidéo dans la liste (secondes depuis le début du premier morceau). */
  position: number;
  /** La barre de lecture, en pixels depuis le bord gauche du bandeau : les marques tombent à l'aplomb de son curseur. */
  track?: { left: number; width: number } | null;
  selected?: string | null;
  /** Clic sur une marque : la page amène la vidéo au moment, comme depuis la frise. */
  onSelect: (item: TimelineItem) => void;
  /** Clic à côté d'une marque : la vidéo va à cette position de la liste. */
  onPickPosition: (position: number) => void;
  groupLabel?: (items: readonly TimelineItem[]) => string;
}

const MARK = 26;
const COUNT_WIDTH = 16;
const ROW = 26;
const BAR_ROW = 10;
const BAR_MIN = 6;
const PAD = 4;
/** Largeur du curseur de la barre de lecture : son centre va de THUMB / 2 à la largeur moins THUMB / 2. */
const THUMB = 16;

function useStripLayout(items: readonly TimelineItem[], segments: readonly VideoSegment[], width: number, track: { left: number; width: number } | null) {
  return useMemo(() => {
    const duration = Math.max(1, playlistDuration(segments));
    // À l'aplomb du curseur de la barre de lecture ; sans elle, une demi-marque de marge de chaque côté.
    const left = track ? track.left + THUMB / 2 : MARK / 2;
    const span = Math.max(1, track ? track.width - THUMB : width - MARK);
    const x = (p: number) => left + (p / duration) * span;
    const toPosition = (px: number) => Math.min(duration, Math.max(0, ((px - left) / span) * duration));
    // Les raccords entre les clips du résumé : un trait discret, comme les tours dans la frise.
    const joins = segments.slice(1).map((_, i) => x(playlistTime(segments, i + 1, segments[i + 1]?.from ?? 0)));
    // Chaque moment à sa place dans la vidéo ; ceux que la vidéo ne montre pas n'y sont pas.
    const placed = items.flatMap((item) => {
      const at = playlistPosition(segments, item.at);
      if (item.kind !== 'battle') return at === null ? [] : [{ ...item, at, start: at, end: at, source: item }];
      // Une bataille se coupe aux limites des clips : on garde la partie montrée.
      return segments.flatMap((s, i) => {
        const from = Math.max(item.start, s.from);
        const to = Math.min(item.end, s.to);
        if (to <= from) return [];
        return [{ ...item, id: `${item.id}-${i}`, at: playlistTime(segments, i, from), start: playlistTime(segments, i, from), end: playlistTime(segments, i, to), source: item }];
      });
    });
    const marks = groupMarks(
      placed.filter((i) => i.kind !== 'battle'),
      x,
      MARK,
    );
    const markWidth = (m: (typeof marks)[number]) => MARK + (m.members.length > 1 ? COUNT_WIDTH : 0);
    const lanes = assignLanes(marks.map((m) => ({ start: x(m.at) - MARK / 2, end: x(m.at) - MARK / 2 + markWidth(m) })), 1);
    const rows = Math.max(1, ...lanes.map((l) => l + 1));
    const bars = placed.filter((i) => i.kind === 'battle');
    return { x, toPosition, joins, marks, markWidth, lanes, rows, bars, height: PAD + rows * ROW + (bars.length > 0 ? BAR_ROW : 0) + PAD };
  }, [items, segments, width, track]);
}

export function MomentsStrip({ items, segments, position, track = null, selected = null, onSelect, onPickPosition, groupLabel }: MomentsStripProps) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const layout = useStripLayout(items, segments, width, track);
  const duration = Math.max(1, playlistDuration(segments));
  const barsTop = PAD + layout.rows * ROW;
  return (
    <div
      ref={ref}
      className={styles.strip}
      style={{ height: layout.height }}
      role="group"
      aria-label="Mes moments sur la vidéo"
      onClick={(event) => {
        // Les moments sont des boutons : leur clic garde son sens (début du moment).
        if ((event.target as Element).closest('button')) return;
        const left = event.clientX - event.currentTarget.getBoundingClientRect().left;
        onPickPosition(layout.toPosition(left));
      }}
    >
      {layout.joins.map((at) => (
        <div key={at} className={styles.join} style={{ left: at }} />
      ))}
      {layout.bars.map((bar) => (
        <button
          key={bar.id}
          type="button"
          className={styles.bar}
          data-selected={bar.source.id === selected}
          style={{ left: layout.x(bar.start), top: barsTop, width: Math.max(layout.x(bar.end) - layout.x(bar.start), BAR_MIN) }}
          title={bar.label}
          aria-label={bar.label}
          aria-pressed={bar.source.id === selected}
          onClick={() => onSelect(bar.source)}
        />
      ))}
      <div className={styles.now} style={{ left: layout.x(Math.min(duration, Math.max(0, position))) }} />
      {layout.marks.map((mark, i) => {
        const label =
          mark.members.length > 1 && groupLabel
            ? `${groupLabel(mark.members.map((m) => m.source))} : ${mark.members.map((m) => m.label).join(' ; ')}`
            : mark.members.map((m) => m.label).join(' ; ');
        const isSelected = mark.members.some((m) => m.source.id === selected);
        return (
          <button
            key={mark.id}
            type="button"
            className={styles.mark}
            data-selected={isSelected}
            style={{ left: layout.x(mark.at) - MARK / 2, top: PAD + (layout.lanes[i] ?? 0) * ROW, width: layout.markWidth(mark) }}
            title={label}
            aria-label={label}
            aria-pressed={isSelected}
            onClick={() => onSelect((mark.members[0] ?? mark).source)}
          >
            <MomentShape kind={mark.kind} />
            {mark.members.length > 1 && <span className={styles.count}>{mark.members.length}</span>}
          </button>
        );
      })}
    </div>
  );
}
