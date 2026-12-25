// Le ciel d'une course : son icône et son nom, les mêmes dans l'en-tête d'Une course et sous les chronos de La semaine.
import type { IconName } from '@/components/Icon';

export type Sky = 'clear' | 'partly_cloudy' | 'mostly_cloudy' | 'overcast';

export const SKIES: Record<Sky, { icon: IconName; name: string }> = {
  clear: { icon: 'sky-clear', name: 'Ciel dégagé' },
  partly_cloudy: { icon: 'sky-partly-cloudy', name: 'Quelques nuages' },
  mostly_cloudy: { icon: 'sky-mostly-cloudy', name: 'Très nuageux' },
  overcast: { icon: 'sky-overcast', name: 'Couvert' },
};
