// Le lecteur vidéo de l'appli, le même partout : l'image, la barre de lecture et une rangée de commandes. La
// lecture est dans usePlayback ; ici, seulement l'affichage. Ce qui se pose sur l'image (classement, carte, mes
// moments, liste de passages) vient de la page, en calques (`layers`) : chacun a sa case dans le menu
// d'affichage, et suit la vidéo par `usePlayerTime` sans que la page se redessine.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useFullscreen } from '@/lib/player/useFullscreen';
import { useLayerChoice } from '@/lib/player/layerChoice';
import { PlayerContext, PlayerTimeContext, type Chapter, type PlayerStop } from '@/lib/player/playerContext';
import { momentsInRanges, type TimeRange, type VideoSegment } from '@/lib/player/playlist';
import { UNREADABLE_VIDEO, usePlayback, type VideoSeek } from '@/lib/player/usePlayback';
import { usePlayerKeys } from '@/lib/player/usePlayerKeys';
import { useVideoSound } from '@/lib/player/videoSound';
import { canWake, isOnPc, useKeepPcOn, usePc, wakePc } from '@/lib/pc';
import { EmptyState } from '../EmptyState';
import { PcGate } from './PcGate';
import { PlayerBar } from './PlayerBar';
import type { VideoRate } from './PlayerMenus';
import { SeekRail } from './SeekRail';
import styles from './VideoPlayer.module.css';

/** Quelque chose posé sur l'image, que l'on peut cacher. */
export interface PlayerLayer {
  /** Retient le choix de le montrer, d'une page à l'autre. */
  id: string;
  /** Son nom dans le menu d'affichage (« Carte »). */
  label: string;
  /** `corner` : en haut à gauche ; `side` : un panneau à droite ; `bottom` : un bandeau en bas, calé sur la barre de lecture. */
  place: 'corner' | 'side' | 'bottom';
  content: ReactNode;
}

export interface VideoPlayerProps {
  /** Nom de la vidéo pour les lecteurs d'écran (« Vidéo de la course »). */
  label: string;
  /** Les morceaux à lire bout à bout ; une nouvelle liste change la vidéo, donc ne pas la recréer à chaque rendu. */
  segments: readonly VideoSegment[];
  layers?: readonly PlayerLayer[];
  /** Les moments forts : un bouton ne lit qu'eux. Dans l'ordre et sans chevauchement ; liste stable. */
  highlights?: readonly TimeRange[];
  /** Les tours, séparés sur la barre de lecture ; liste stable. */
  chapters?: readonly Chapter[];
  /** Les moments précédent et suivant des boutons de saut. */
  stops?: readonly PlayerStop[];
  /** Demande d'aller à un instant ; la lecture démarre. */
  seek?: VideoSeek | null;
  /** La lecture part d'elle-même, et de nouveau quand la vidéo change. */
  autoPlay?: boolean;
  /** Texte quand il n'y a pas de vidéo. */
  empty: string;
}

/** Saut des flèches du clavier, en secondes de vidéo. */
const KEY_STEP_S = 5;

const NO_LAYERS: readonly PlayerLayer[] = [];
const NO_RANGES: readonly TimeRange[] = [];
const NO_CHAPTERS: readonly Chapter[] = [];
const NO_STOPS: readonly PlayerStop[] = [];

export function VideoPlayer({
  label,
  segments: given,
  layers = NO_LAYERS,
  highlights = NO_RANGES,
  chapters = NO_CHAPTERS,
  stops = NO_STOPS,
  seek = null,
  autoPlay = false,
  empty,
}: VideoPlayerProps) {
  const playerRef = useRef<HTMLDivElement | null>(null);
  const [rate, setRate] = useState<VideoRate>('1');
  const [sound, changeSound] = useVideoSound();
  const [highlightsOnly, setHighlightsOnly] = useState(false);
  // Un passage demandé de l'extérieur (un tour) se regarde en entier, pas seulement ses moments forts.
  const [seenSeek, setSeenSeek] = useState(seek?.key);
  if (seek?.key !== seenSeek) {
    setSeenSeek(seek?.key);
    if (seek) setHighlightsOnly(false);
  }
  const only = highlightsOnly && highlights.length > 0 ? highlights : null;
  const layerChoice = useLayerChoice();
  const toggleFullscreen = useFullscreen(playerRef);
  // Page web privée : la vidéo est sur le PC. Tant qu'il dort, le lecteur marche sans image.
  const onPc = useMemo(() => given.some((s) => isOnPc(s.src)), [given]);
  const pc = usePc(onPc);
  const asleep = onPc && pc?.state !== 'on';
  const segments = useMemo(() => (asleep ? given.map((s) => ({ ...s, src: null })) : given), [asleep, given]);
  const { videoRef, videoProps, playing, failed, now, position, duration, controls: playback } = usePlayback({
    segments,
    only,
    onOutside: () => setHighlightsOnly(false),
    sound,
    rate: Number(rate),
    seek,
    ...(autoPlay ? { autoPlay } : {}),
  });
  useKeepPcOn(onPc && !asleep, playing);
  // Allumé d'ici pour voir cette vidéo : elle part dès qu'il répond, là où j'en suis.
  const woken = useRef(false);
  const controls = useMemo(() => {
    if (!asleep) return playback;
    // Lecture, au clic ou au clavier, allume le PC : c'est ce qu'il faut pour lire.
    return {
      ...playback,
      toggle: () => {
        if (!pc || !canWake(pc)) return;
        woken.current = true;
        wakePc();
      },
    };
  }, [asleep, pc, playback]);
  const latestNow = useRef(now);
  useEffect(() => {
    latestNow.current = now;
  });
  useEffect(() => {
    if (asleep || !woken.current) return;
    woken.current = false;
    if (latestNow.current !== null) playback.goTo(latestNow.current, true);
  }, [asleep, playback]);
  const hasVideo = given.some((s) => s.src !== null);
  usePlayerKeys(
    playerRef,
    segments.length > 0
      ? { toggle: controls.toggle, back: () => controls.skip(-KEY_STEP_S), forward: () => controls.skip(KEY_STEP_S), frame: controls.stepFrame }
      : null,
  );

  const playMoment = useCallback(
    (moment: Pick<PlayerStop, 'start' | 'at'>) => {
      const [strong] = only ? momentsInRanges([moment], only) : [];
      // Un moment que les moments forts ne montrent pas : on les quitte, sinon il serait coupé.
      if (only && !strong) setHighlightsOnly(false);
      controls.goTo((strong ?? moment).start, true);
    },
    [controls, only],
  );
  const reachable = useMemo(() => (only ? momentsInRanges(stops, only) : stops), [only, stops]);
  const player = useMemo(() => ({ segments, duration, chapters, only, controls, playMoment }), [segments, duration, chapters, only, controls, playMoment]);
  const time = useMemo(() => ({ now, position }), [now, position]);

  if (segments.length === 0) {
    return (
      <div className={styles.frame} data-empty>
        <EmptyState title={empty} />
      </div>
    );
  }

  const shown = (place: PlayerLayer['place']) => layers.filter((l) => l.place === place && layerChoice.shown(l.id));
  return (
    <PlayerContext value={player}>
      <PlayerTimeContext value={time}>
        <div ref={playerRef} className={styles.player} data-video-player data-video={hasVideo} data-gutter={layers.some((l) => l.place === 'bottom')}>
          <div className={styles.frame} data-empty={!hasVideo}>
            {asleep ? (
              pc && (
                <PcGate status={pc} onWake={controls.toggle} />
              )
            ) : hasVideo ? (
              <video ref={videoRef} {...videoProps} className={styles.video} preload="metadata" playsInline aria-label={label} onClick={controls.toggle} />
            ) : (
              <EmptyState title={empty} />
            )}
            {hasVideo && failed && (
              <div className={styles.failed}>
                <EmptyState title={UNREADABLE_VIDEO} />
              </div>
            )}
            <div className={styles.layers}>
              <div className={styles.upper}>
                <div className={styles.corner}>{shown('corner').map((l) => <div key={l.id} data-layer={l.id}>{l.content}</div>)}</div>
                {shown('side').map((l) => (
                  <div key={l.id} className={styles.side} data-layer={l.id}>
                    {l.content}
                  </div>
                ))}
              </div>
              {shown('bottom').map((l) => (
                <div key={l.id} className={styles.bottom} data-layer={l.id}>
                  {l.content}
                </div>
              ))}
            </div>
          </div>
          <div className={styles.bars}>
            <SeekRail highlights={highlights} />
            <PlayerBar
              playing={playing}
              stops={reachable}
              sound={sound}
              onSound={changeSound}
              rate={rate}
              onRate={setRate}
              onFullscreen={toggleFullscreen}
              {...(highlights.length > 0
                ? { highlights: { on: highlightsOnly, duration: highlights.reduce((sum, r) => sum + r.to - r.from, 0), onToggle: () => setHighlightsOnly((on) => !on) } }
                : {})}
              layers={layers}
              layerChoice={layerChoice}
            />
          </div>
        </div>
      </PlayerTimeContext>
    </PlayerContext>
  );
}
