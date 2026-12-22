// Le son des vidéos : volume et coupure, retenus d'une page et d'une séance à l'autre, les mêmes partout.
import { useState } from 'react';

export interface VideoSound {
  volume: number;
  muted: boolean;
}

const SOUND_KEY = 'iretro.video.sound';

const readSound = (): VideoSound => {
  try {
    const stored = JSON.parse(window.localStorage.getItem(SOUND_KEY) ?? 'null') as { volume?: unknown; muted?: unknown } | null;
    if (stored && typeof stored.volume === 'number' && stored.volume >= 0 && stored.volume <= 1) {
      return { volume: stored.volume, muted: stored.muted === true };
    }
  } catch {
    // réglage illisible : le son par défaut
  }
  return { volume: 1, muted: false };
};

export const isSilent = (sound: VideoSound): boolean => sound.muted || sound.volume === 0;

/** Coupe le son, ou le remet à son volume. */
export const toggledSound = (sound: VideoSound): VideoSound =>
  isSilent(sound) ? { volume: sound.volume || 1, muted: false } : { ...sound, muted: true };

export function useVideoSound(): [VideoSound, (sound: VideoSound) => void] {
  const [sound, setSound] = useState(readSound);
  const change = (next: VideoSound) => {
    setSound(next);
    try {
      window.localStorage.setItem(SOUND_KEY, JSON.stringify(next));
    } catch {
      // sans stockage, le réglage vaut pour la séance
    }
  };
  return [sound, change];
}
