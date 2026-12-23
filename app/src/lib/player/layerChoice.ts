// Les calques que je montre ou cache sur la vidéo : un choix par calque, retenu d'une page et d'une séance à
// l'autre. Un calque jamais touché est montré.
import { useState } from 'react';

const LAYERS_KEY = 'iretro.video.layers';

type Choices = Record<string, boolean>;

const readChoices = (): Choices => {
  try {
    const stored: unknown = JSON.parse(window.localStorage.getItem(LAYERS_KEY) ?? 'null');
    if (stored && typeof stored === 'object') {
      return Object.fromEntries(Object.entries(stored).filter((entry): entry is [string, boolean] => typeof entry[1] === 'boolean'));
    }
  } catch {
    // réglage illisible : tout est montré
  }
  return {};
};

export interface LayerChoice {
  shown: (id: string) => boolean;
  toggle: (id: string) => void;
}

export function useLayerChoice(): LayerChoice {
  const [choices, setChoices] = useState(readChoices);
  const shown = (id: string) => choices[id] ?? true;
  return {
    shown,
    toggle: (id) => {
      const next = { ...choices, [id]: !shown(id) };
      setChoices(next);
      try {
        window.localStorage.setItem(LAYERS_KEY, JSON.stringify(next));
      } catch {
        // sans stockage, le choix vaut pour la séance
      }
    },
  };
}
