// L'écran d'un téléphone, tenu en hauteur ou à l'horizontale : la page Mes moments y prend une autre forme.
import { useSyncExternalStore } from 'react';

export type PhoneScreen = 'upright' | 'sideways' | null;

// Petit et tactile : une fenêtre d'ordinateur rétrécie garde toutes ses pages, et sa vidéo en cours.
const UPRIGHT = '(max-width: 600px) and (pointer: coarse)';
const SIDEWAYS = '(max-height: 500px) and (orientation: landscape) and (pointer: coarse)';

function subscribe(onChange: () => void): () => void {
  const queries = [UPRIGHT, SIDEWAYS].map((query) => window.matchMedia(query));
  queries.forEach((query) => query.addEventListener('change', onChange));
  return () => queries.forEach((query) => query.removeEventListener('change', onChange));
}

function read(): PhoneScreen {
  if (window.matchMedia(SIDEWAYS).matches) return 'sideways';
  return window.matchMedia(UPRIGHT).matches ? 'upright' : null;
}

export const usePhone = (): PhoneScreen => useSyncExternalStore(subscribe, read);
