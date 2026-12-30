// Le même virage en vidéo, moi à gauche et un autre pilote à droite : les deux voitures partent de l'endroit cliqué, et sur
// chaque image, ce que fait son pilote. Dessous, les deux tours déroulés : un clic y ramène les deux voitures.
import { useMemo, useRef, useState } from 'react';
import { clipAround, lapPath, whenAt, whereAt, type DrivenLap, type Driving, type Span } from '@/lib/drivenLap';
import { canWake, isOnPc, useKeepPcOn, usePc, wakePc } from '@/lib/pc';
import { useLayerChoice } from '@/lib/player/layerChoice';
import { PlayerContext, PlayerTimeContext } from '@/lib/player/playerContext';
import { clipSegments, type VideoSegment } from '@/lib/player/playlist';
import { useFullscreen } from '@/lib/player/useFullscreen';
import { useLapVideos, type FilmedLap } from '@/lib/player/useLapVideos';
import { UNREADABLE_VIDEO } from '@/lib/player/usePlayback';
import { usePlayerKeys } from '@/lib/player/usePlayerKeys';
import { useVideoSound } from '@/lib/player/videoSound';
import { Dialog } from '../Dialog';
import { EmptyState } from '../EmptyState';
import { PcGate } from '@/components/player/PcGate';
import { PlayerBar } from '@/components/player/PlayerBar';
import type { VideoRate } from '@/components/player/PlayerMenus';
import { Techniques, Values } from './DrivingTip';
import type { Turn } from './layers';
import { UnrolledLaps } from './UnrolledLaps';
import styles from './LapVideos.module.css';

/** Un tour à voir. */
export interface LapToWatch {
  lap: DrivenLap;
  name: string;
  /** Les films où on le voit, en secondes de session ; vide : pas filmé. */
  films: readonly VideoSegment[];
}

export interface LapVideosProps {
  driving: Driving;
  /** Le mien d'abord. Liste stable. */
  laps: readonly [LapToWatch, ...LapToWatch[]];
  corner: Turn;
  /** Ce qu'il faut voir du virage, et l'endroit cliqué, en avancement. */
  span: Span;
  m: number;
  onClose: () => void;
}

const LEAD_S = 1; // juste avant l'endroit cliqué : le temps de le voir arriver
const KEY_STEP_S = 1;
const NONE: readonly [] = [];

export function LapVideos({ driving, laps, corner, span, m, onClose }: LapVideosProps) {
  const root = useRef<HTMLDivElement>(null);
  const [rate, setRate] = useState<VideoRate>('1');
  const [sound, changeSound] = useVideoSound();
  const layerChoice = useLayerChoice();
  const onFullscreen = useFullscreen(root);
  const clip = useMemo(() => clipAround(span, m, driving.length_m), [span, m, driving]);
  // Page web privée : les films sont sur le PC. Tant qu'il dort, les tours se déroulent sans image.
  const onPc = laps.some(({ films }) => films.some(({ src }) => isOnPc(src)));
  const pc = usePc(onPc);
  const asleep = onPc && pc?.state !== 'on';
  const filmed = useMemo(() => {
    const cut = ({ lap, films }: LapToWatch): FilmedLap => {
      const path = lapPath(lap, driving);
      const [from, to] = clip.map((at) => whenAt(lap, path, at)) as [number, number];
      const segments = clipSegments(films, { from, to });
      return { lap, path, segments: asleep ? segments.map((one) => ({ ...one, src: null })) : segments };
    };
    const [mine, ...others] = laps;
    return [cut(mine), ...others.map(cut)] as const;
  }, [laps, driving, clip, asleep]);
  const [me] = filmed;
  const start = whereAt(me.lap, me.path, whenAt(me.lap, me.path, m) - LEAD_S);
  const { sides, leader, controls: played, goToPlace } = useLapVideos(filmed, clip, start, sound, Number(rate));
  const { playing, now, position, duration } = leader;
  useKeepPcOn(onPc && !asleep, playing);
  // Lecture allume le PC quand il dort ; il répond, et les films partent d'eux-mêmes.
  const controls = useMemo(() => (asleep ? { ...played, toggle: () => { if (pc && canWake(pc)) wakePc(); } } : played), [asleep, pc, played]);
  usePlayerKeys(root, { toggle: controls.toggle, back: () => controls.skip(-KEY_STEP_S), forward: () => controls.skip(KEY_STEP_S), frame: controls.stepFrame });

  const segments = leader === sides[0]?.playback ? filmed[0].segments : (filmed[1]?.segments ?? NONE);
  const player = useMemo(() => ({ segments, duration, chapters: NONE, only: null, controls, playMoment: () => undefined }), [segments, duration, controls]);
  const time = useMemo(() => ({ now, position }), [now, position]);
  const places = sides.map(({ at }) => at);
  const read = laps.map(({ name }, i) => ({ name, lap: (filmed[i] ?? me).lap, path: (filmed[i] ?? me).path }));
  const [mine, ...others] = read.map(({ lap, path }) => ({ lap, path })); // leurs noms sont sur les images
  return (
    <Dialog title={corner.name} size={laps.length > 1 ? 'xl' : 'lg'} onClose={onClose}>
      <PlayerContext value={player}>
        <PlayerTimeContext value={time}>
          <div ref={root} className={styles.root} data-video-player>
            <div className={styles.panes} data-count={laps.length}>
              {read.map(({ name, lap, path }, i) => {
                const [side, film] = [sides[i], filmed[i]?.segments ?? NONE];
                if (!side) return null;
                const { videoRef, videoProps, failed } = side.playback;
                return (
                  <figure key={i} className={styles.pane} aria-label={name}>
                    {film.length > 0 && !asleep && <video ref={videoRef} {...videoProps} className={styles.video} preload="auto" playsInline muted={leader !== side.playback || sound.muted} aria-label={`${name}, ${corner.name}`} onClick={controls.toggle} />}
                    {(film.length === 0 || failed) && (
                      <div className={styles.empty}>
                        <EmptyState title={failed ? UNREADABLE_VIDEO : 'Tour pas filmé'} />
                      </div>
                    )}
                    <figcaption className={styles.strip}>
                      <strong className={styles.name}>{name}</strong>
                      <Values lap={lap} path={path} at={side.at} unit={i === 0} />
                      <span className={styles.techniques}>
                        <Techniques techniques={lap.techniques.filter(({ from_m, to_m }) => side.at >= from_m && side.at < to_m)} />
                      </span>
                    </figcaption>
                  </figure>
                );
              })}
              {asleep && pc && (
                <div className={styles.gate}>
                  <PcGate status={pc} onWake={controls.toggle} />
                </div>
              )}
            </div>
            <div className={styles.bars}>
              {mine && <UnrolledLaps laps={[mine, ...others]} turns={NONE} span={clip} at={places} onPick={(at) => goToPlace(at)} />}
              <PlayerBar playing={playing} stops={NONE} sound={sound} onSound={changeSound} rate={rate} onRate={setRate} onFullscreen={onFullscreen} layers={NONE} layerChoice={layerChoice} />
            </div>
          </div>
        </PlayerTimeContext>
      </PlayerContext>
    </Dialog>
  );
}
