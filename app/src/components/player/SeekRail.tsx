// La barre de lecture, sur toute la largeur de l'image : la partie vue, les tours séparés par un vide (comme les
// chapitres d'une vidéo YouTube) et les moments forts plus clairs. Le curseur est un vrai champ du navigateur,
// invisible par-dessus : clavier et lecteurs d'écran marchent sans rien réécrire.
import { useState } from 'react';
import { usePlayer, usePlayerTime } from '@/lib/player/playerContext';
import { formatClock, locatePlaylist, playlistPosition, type TimeRange } from '@/lib/player/playlist';
import styles from './SeekRail.module.css';

export interface SeekRailProps {
  /** Les moments forts, plus clairs sur la barre. */
  highlights: readonly TimeRange[];
}

export function SeekRail({ highlights }: SeekRailProps) {
  const { segments, duration, chapters, only, controls } = usePlayer();
  const { position } = usePlayerTime();
  const [hover, setHover] = useState<number | null>(null);
  const total = Math.max(1, duration);
  const percent = (p: number) => `${(100 * Math.min(total, Math.max(0, p))) / total}%`;
  const starts = chapters.flatMap((c) => {
    const p = playlistPosition(segments, c.at);
    return p === null || p <= 0 ? [] : [{ p, label: c.label }];
  });
  const lit = highlights.flatMap(({ from, to }) => {
    const p = playlistPosition(segments, from);
    return p === null ? [] : [{ p, length: to - from }];
  });
  const hoverTime = hover === null ? null : (locatePlaylist(segments, hover)?.t ?? null);
  const hoverChapter = hoverTime === null ? undefined : chapters.findLast((c) => c.at <= hoverTime);
  return (
    <div
      className={styles.rail}
      onPointerMove={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        setHover(Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * total);
      }}
      onPointerLeave={() => setHover(null)}
    >
      <input
        className={styles.input}
        type="range"
        min={0}
        max={total}
        step={0.1}
        value={position}
        aria-label="Avancer dans la vidéo"
        aria-valuetext={`${formatClock(position)} sur ${formatClock(duration)}`}
        onChange={(event) => controls.goToPosition(Number(event.target.value))}
      />
      <div className={styles.track} data-highlights-only={only !== null}>
        {lit.map(({ p, length }) => (
          <span key={p} className={styles.highlight} style={{ left: percent(p), width: percent(length) }} />
        ))}
        <span className={styles.played} style={{ width: percent(position) }} />
        {starts.map(({ p }) => (
          <span key={p} className={styles.chapter} style={{ left: percent(p) }} />
        ))}
      </div>
      <span className={styles.thumb} style={{ left: percent(position) }} />
      {hover !== null && (
        <span className={styles.bubble} style={{ left: percent(hover) }}>
          {hoverChapter && <strong>{hoverChapter.label}</strong>}
          {formatClock(hover)}
        </span>
      )}
    </div>
  );
}
