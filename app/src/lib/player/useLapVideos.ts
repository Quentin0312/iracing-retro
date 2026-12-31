// Deux tours lus ensemble, chacun dans son film : ils partent du même endroit de la piste, puis roulent chacun à leur
// allure, le plus rapide s'échappe. La lecture ne part que lorsque les deux images sont prêtes.
// Le premier film commande (le son, la barre, le clavier), l'autre le suit : c'est le même
// moteur (usePlayback), recalé par sa vitesse quand il s'écarte de quelques images.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { whenAt, whereAt, type DrivenLap, type Path, type Span } from '../drivenLap';
import { END_MARGIN_S, locatePlaylist, playlistDuration, playlistTime, segmentFor, videoSeconds, type VideoSegment } from './playlist';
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
  /** La lecture est lancée, ou part dès que les deux images sont prêtes. */
  playing: boolean;
  controls: PlaybackControls;
  /** Amène les deux voitures à cet endroit du tour. */
  goToPlace: (m: number, play?: boolean) => void;
}

const SILENT: VideoSound = { volume: 0, muted: true };
const NOTHING: readonly VideoSegment[] = [];
const FAR_S = 0.5; // plus loin, il saute au lieu de rattraper
const CATCH_UP = 0.3; // part de sa vitesse en plus ou en moins pour revenir
const HALF_FRAME_S = 1 / 120;
const LONGEST_WAIT_MS = 5000; // un film qui n'arrive pas ne bloque pas l'autre

/** De combien change la vitesse d'un film en retard de `late` secondes ; `null` : trop loin, il faut sauter. */
export function catchUp(late: number): number | null {
  if (Math.abs(late) > FAR_S) return null;
  return 1 + Math.max(-CATCH_UP, Math.min(CATCH_UP, late * 2));
}

/** Où doit en être un film à l'instant `t`, et s'il roule. Tant que le jeu y était figé, il attend sur sa dernière image. */
export function placeIn(segment: VideoSegment, end: number, t: number): { target: number; rolling: boolean } {
  const frozen = segment.jumps?.find((jump) => t > jump.from && t < jump.to);
  if (frozen) return { target: frozen.from, rolling: false };
  return { target: Math.min(Math.max(t, segment.from), end - END_MARGIN_S), rolling: t >= segment.from && t < end - END_MARGIN_S };
}

/** L'image demandée est là, et la suite aussi : la lecture partirait tout de suite. */
const ready = (video: HTMLVideoElement | null) => !video || video.error !== null || (!video.seeking && video.readyState >= HTMLMediaElement.HAVE_FUTURE_DATA);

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

  const holding = useRef(false); // les deux films attendent, en pause, de partir ensemble
  const asked = useRef<number | null>(null);
  /** Met l'autre film là où il doit être quand le premier en est à `t`. */
  const follow = (t: number) => {
    const [film, video] = [other?.segments ?? NOTHING, follower.videoRef.current];
    const [opening] = film;
    if (!opening || opening.src === null || !video) return;
    const { target, rolling } = placeIn(opening, endOf(film), beside(t, anchorNow.current));
    const running = leader.playing && !holding.current && rolling;
    if (!running) {
      // En pause, ou plus rien à montrer : il s'arrête sur la bonne image. À la fin de l'autre, il finit seul.
      const finishing = !holding.current && !leader.playing && !video.paused && t >= endOf(lead.segments) - 2 * END_MARGIN_S;
      if (finishing || (video.paused && asked.current !== null && Math.abs(asked.current - target) < HALF_FRAME_S)) return;
      asked.current = target;
      follower.controls.goTo(target, false);
      return;
    }
    asked.current = null;
    if (video.seeking || (!video.paused && video.readyState < HTMLMediaElement.HAVE_FUTURE_DATA)) return;
    const pace = video.paused ? null : catchUp(videoSeconds(opening, opening.videoStart, target) - video.currentTime);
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

  const [launch, setLaunch] = useState<number | null>(null); // change à chaque départ demandé ; `null` : aucun en attente
  const going = playing || launch !== null;
  const hold = (on: boolean) => {
    holding.current = on;
    setLaunch((n) => (on ? (n ?? 0) + 1 : null));
  };
  /** Amène les deux films, le premier à `t`, puis les fait partir ensemble si `play`. */
  const bring = (t: number, play: boolean) => {
    hold(play);
    led.goTo(t, false);
  };
  const { controls: followed } = follower;
  useEffect(() => {
    if (launch === null) return undefined;
    const since = performance.now();
    let frame = 0;
    const check = () => {
      const films = [leader.videoRef.current, follower.videoRef.current];
      if (!films.every(ready) && performance.now() - since < LONGEST_WAIT_MS) {
        frame = requestAnimationFrame(check);
        return;
      }
      holding.current = false;
      setLaunch(null);
      const [first, second] = films;
      if ((latestNow.current ?? 0) >= endOf(lead.segments) - 2 * END_MARGIN_S) return;
      // L'autre peut être déjà au bout de son film, ou pas encore à son début : `follow` le lancera à son heure.
      const wanted = beside(latestNow.current ?? 0, anchorNow.current);
      if (second?.paused && other && wanted >= (other.segments[0]?.from ?? Infinity) && wanted < endOf(other.segments) - 2 * END_MARGIN_S) followed.toggle();
      if (!first || first.paused) led.toggle();
    };
    frame = requestAnimationFrame(check);
    return () => cancelAnimationFrame(frame);
    // un départ à la fois : ce qu'il lit est à jour quand il a lieu
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [launch]);

  const goToPlace = (m: number, play = going) => {
    const at = Math.min(Math.max(m, span[0]), span[1]);
    anchorNow.current = at;
    setAnchor(at);
    bring(whenOf(lead, at), play);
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
  const toggle = () => {
    if (launch !== null) hold(false);
    else if (playing) led.toggle();
    else if (finished) goToPlace(start, true);
    else hold(true);
  };
  const skip = (seconds: number) => {
    const { segments } = lead;
    const t = latestNow.current ?? segments[0]?.from ?? 0;
    const position = playlistTime(segments, segmentFor(segments, t) ?? 0, t) + seconds;
    const place = locatePlaylist(segments, Math.min(position, playlistDuration(segments) - END_MARGIN_S));
    if (place) bring(place.t, going);
  };
  const stepFrame = (direction: -1 | 1) => {
    hold(false);
    led.stepFrame(direction);
  };
  const gestures = useRef({ toggle, skip, stepFrame });
  useEffect(() => {
    gestures.current = { toggle, skip, stepFrame };
  });
  const controls = useMemo<PlaybackControls>(
    () => ({ ...led, toggle: () => gestures.current.toggle(), skip: (seconds) => gestures.current.skip(seconds), stepFrame: (direction) => gestures.current.stepFrame(direction) }),
    [led],
  );

  const shown = now ?? whenOf(lead, anchor);
  const sides = laps.map((side, i) => {
    if (i === first) return { playback: leader, at: whereAt(side.lap, side.path, shown) };
    // Sans film, sa voiture roule quand même sur le tour déroulé.
    const t = side.segments.some(({ src }) => src !== null) && follower.now !== null ? follower.now : beside(shown, anchor);
    return { playback: follower, at: Math.min(Math.max(whereAt(side.lap, side.path, t), span[0]), span[1]) };
  });
  return { sides, leader, playing: going, controls, goToPlace };
}

