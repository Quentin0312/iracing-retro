import type { RefObject } from 'react';

/** Met un lecteur entier en plein écran (image, habillage et commandes, pas la vidéo seule), ou en sort. */
export function useFullscreen(ref: RefObject<HTMLElement | null>): () => void {
  return () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void ref.current?.requestFullscreen();
  };
}
