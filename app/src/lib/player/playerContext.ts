// Ce qu'un calque posé sur la vidéo sait du lecteur, sans que la page le lui passe. Deux contextes : le premier
// ne change presque jamais, le second change à chaque image. Un calque ne redessine ainsi que ce qui suit la vidéo.
import { createContext, useContext } from 'react';
import type { TimeRange, VideoSegment } from './playlist';
import type { PlaybackControls } from './usePlayback';

/** Un repère de la barre de lecture (un tour) : son début, en secondes de session, et son nom. */
export interface Chapter {
  at: number;
  label: string;
}

/** Un moment qu'on peut aller voir : son début, son instant fort (secondes de session) et son nom. */
export interface PlayerStop {
  start: number;
  at: number;
  label: string;
}

export interface PlayerState {
  segments: readonly VideoSegment[];
  duration: number;
  chapters: readonly Chapter[];
  /** Les passages lus quand on ne regarde que les moments forts ; `null` : tout est lu. */
  only: readonly TimeRange[] | null;
  controls: PlaybackControls;
  /** Lance la vidéo juste avant un moment. */
  playMoment: (moment: Pick<PlayerStop, 'start' | 'at'>) => void;
}

export interface PlayerTime {
  /** Instant montré, en secondes de session ; `null` sans rien à lire. */
  now: number | null;
  /** Le même instant dans la vidéo, en secondes depuis son début. */
  position: number;
}

export const PlayerContext = createContext<PlayerState | null>(null);
export const PlayerTimeContext = createContext<PlayerTime | null>(null);

/** Le lecteur autour de ce calque : la liste lue, les tours, les gestes. */
export function usePlayer(): PlayerState {
  const player = useContext(PlayerContext);
  if (!player) throw new Error('usePlayer : ce composant se pose dans un VideoPlayer (layers).');
  return player;
}

/** L'instant montré : le composant se redessine à chaque image. */
export function usePlayerTime(): PlayerTime {
  const time = useContext(PlayerTimeContext);
  if (!time) throw new Error('usePlayerTime : ce composant se pose dans un VideoPlayer (layers).');
  return time;
}
