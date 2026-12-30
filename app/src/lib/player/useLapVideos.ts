// Deux tours lus ensemble, chacun dans son film : ils partent du même endroit de la piste, puis roulent chacun à leur
// allure, le plus rapide s'échappe. Le premier film commande (le son, la barre, le clavier), l'autre le suit : c'est le
// même moteur (usePlayback), recalé par sa vitesse quand il s'écarte de quelques images.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { whenAt, whereAt, type DrivenLap, type Path, type Span } from '../drivenLap';
import { END_MARGIN_S, type VideoSegment } from './playlist';
import { usePlayback, type Playback, type PlaybackControls } from './usePlayback';
import type { VideoSound } from './videoSound';

/** Un tour et son film. */
export interface FilmedLap {
  lap: DrivenLap;
  path: Path;
  /** Ce que son film montre du bout de tour regardé ; vide : pas filmé. Liste stable. */
  segments: readonly VideoSegment[];
}

export interface LapVideos {
  /** Le lecteur et l'endroit de chaque tour, dans l'ordre reçu. */
  sides: readonly { playback: Pick<Playback, 'videoRef' | 'videoProps' | 'failed'>; at: number }[];
  /** Celui qui commande : le temps montré, la durée et la lecture sont les siens. */
  leader: Playback;
  controls: PlaybackControls;
  /** Amène les deux voitures à cet endroit du tour. */
  goToPlace: (m: number, play?: boolean) => void;
}

const SILENT: VideoSound = { volume: 0, muted: true };
const NOTHING: readonly VideoSegment[] = [];
const FAR_S = 0.5; // plus loin, il saute au lieu de rattraper
const CATCH_UP = 0.3; // part de sa vitesse en plus ou en moins pour revenir
const HALF_FRAME_S = 1 / 120;

/** De combien change la vitesse d'un film en retard de `late` secondes ; `null` : trop loin, il faut sauter. */
export function catchUp(late: number): number | null {
  if (Math.abs(late) > FAR_S) return null;
  return 1 + Math.max(-CATCH_UP, Math.min(CATCH_UP, late * 2));
}

const endOf = (segments: readonly VideoSegment[]) => segments.at(-1)?.to ?? 0;

/** `span` : le bout de tour regardé ; `start` : l'endroit où la lecture commence. Le premier tour qui a un film commande. */
export function useLapVideos(laps: readonly [FilmedLap, ...FilmedLap[]], span: Span, start: number, sound: VideoSound, rate: number): LapVideos {
  const first = Math.max(0, laps.findIndex(({ segments }) => segments.length > 0));
  const lead = laps[first] ?? laps[0];
  const other = laps[1 - first];
  const [anchor, setAnchor] = useState(start); // là où les deux voitures étaient ensemble
  const whenOf = ({ lap, path }: FilmedLap, m: number) => whenAt(lap, path, m);
  /** L'instant de l'autre tour quand le premier en est à `t`. */
  const beside = (t: number, from: number) => (other ? whenOf(other, from) + t - whenOf(lead, from) : t);

  const anchorNow = useRef(anchor);
  const onLead = useRef<(t: number) => void>(() => undefined);
  const leader = usePlayback({ segments: lead.segments, sound, rate, onTime: useCallback((t: number) => onLead.current(t), []) });
  const follower = usePlayback({ segments: other?.segments ?? NOTHING, sound: SILENT, rate, beside: true });

  const asked = useRef<number | null>(null);
  /** Met l'autre film là où il doit être quand le premier en est à `t`. */
  const follow = (t: number) => {
    const [film, video] = [other?.segments ?? NOTHING, follower.videoRef.current];
    const [opening] = film;
    if (!opening || opening.src === null || !video) return;
    const wanted = beside(t, anchorNow.current);
    const target = Math.min(Math.max(wanted, opening.from), endOf(film) - END_MARGIN_S);
    const running = leader.playing && wanted >= opening.from && wanted < endOf(film) - END_MARGIN_S;
    if (!running) {
      // En pause, ou plus rien à montrer : il s'arrête sur la bonne image. À la fin de l'autre, il finit seul.
      const finishing = !leader.playing && !video.paused && t >= endOf(lead.segments) - 2 * END_MARGIN_S;
      if (finishing || (video.paused && asked.current !== null && Math.abs(asked.current - target) < HALF_FRAME_S)) return;
      asked.current = target;
      follower.controls.goTo(target, false);
      return;
    }
    asked.current = null;
    if (video.seeking || (!video.paused && video.readyState < HTMLMediaElement.HAVE_FUTURE_DATA)) return;
    const pace = video.paused ? null : catchUp(target - (opening.videoStart + video.currentTime));
    if (pace === null) follower.controls.goTo(target, true);
    else video.playbackRate = rate * pace;
  };
  useEffect(() => {
    onLead.current = follow;
  });

  const { controls: led, playing, now } = leader;
  const latestNow = useRef(now);
  useEffect(() => {
    latestNow.current = now;
  });
  // Lecture ou pause du premier : l'autre fait pareil.
  useEffect(() => {
    if (latestNow.current !== null) onLead.current(latestNow.current);
  }, [playing]);

  const goToPlace = (m: number, play?: boolean) => {
    const at = Math.min(Math.max(m, span[0]), span[1]);
    anchorNow.current = at;
    setAnchor(at);
    led.goTo(whenOf(lead, at), play);
  };
  // À l'ouverture, et quand les films arrivent (le PC vient de s'allumer) : on part de l'endroit demandé.
  const latest = useRef(goToPlace);
  useEffect(() => {
    latest.current = goToPlace;
  });
  useEffect(() => {
    latest.current(anchorNow.current, true);
  }, [lead.segments]);

  const finished = now !== null && now >= endOf(lead.segments) - 2 * END_MARGIN_S;
  const toggle = () => (!playing && finished ? goToPlace(start, true) : led.toggle());
  const latestToggle = useRef(toggle);
  useEffect(() => {
    latestToggle.current = toggle;
  });
  const controls = useMemo<PlaybackControls>(() => ({ ...led, toggle: () => latestToggle.current() }), [led]);

  const shown = now ?? whenOf(lead, anchor);
  const sides = laps.map((side, i) => {
    if (i === first) return { playback: leader, at: whereAt(side.lap, side.path, shown) };
    // Sans film, sa voiture roule quand même sur le tour déroulé.
    const t = side.segments.some(({ src }) => src !== null) && follower.now !== null ? follower.now : beside(shown, anchor);
    return { playback: follower, at: Math.min(Math.max(whereAt(side.lap, side.path, t), span[0]), span[1]) };
  });
  return { sides, leader, controls, goToPlace };
}

