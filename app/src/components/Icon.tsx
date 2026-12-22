// Icônes en SVG dessinées au trait : jamais d'emoji ni de caractère spécial (rendu variable selon l'écran).
import type { ReactElement } from 'react';

export type IconName = 'menu' | 'grid' | 'home' | 'list' | 'calendar' | 'trend' | 'clock' | 'info' | 'play' | 'pause' | 'arrow-right' | 'arrow-left' | 'fullscreen' | 'close' | 'moments' | 'previous' | 'next' | 'volume' | 'muted';

const paths: Record<IconName, ReactElement> = {
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  grid: <path d="M4.5 4.5h6v6h-6zM13.5 4.5h6v6h-6zM4.5 13.5h6v6h-6zM13.5 13.5h6v6h-6z" />,
  home: <path d="M3 11.5 12 4l9 7.5M5.5 10v9.5h13V10" />,
  list: <path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01" />,
  calendar: <path d="M4 6.5h16v13H4zM4 10.5h16M8 4v4M16 4v4" />,
  trend: <path d="M4 17l5-5 4 3 7-8M15 7h5v5" />,
  clock: <path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7.5V12l3 2" />,
  info: <path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5.5M12 7.5h.01" />,
  play: <path d="M8 5.5v13l10-6.5z" />,
  pause: <path d="M8.5 5.5v13M15.5 5.5v13" />,
  'arrow-right': <path d="M5 12h14M13 6l6 6-6 6" />,
  'arrow-left': <path d="M19 12H5M11 6l-6 6 6 6" />,
  fullscreen: <path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  previous: <path d="M6 5.5v13M18.5 5.5v13L9 12z" fill="currentColor" />,
  next: <path d="M18 5.5v13M5.5 5.5v13L15 12z" fill="currentColor" />,
  volume: <path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" />,
  muted: <path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4zM15.5 9.5l5 5M20.5 9.5l-5 5" />,
  // Mes moments : les formes de la frise (triangle, losange) sur la ligne du temps.
  moments: <path d="M3 20h18M4 16l3.5-6 3.5 6zM17 8.5l3.5 3.5-3.5 3.5-3.5-3.5z" />,
};

export interface IconProps {
  name: IconName;
  /** Côté en pixels. */
  size?: number;
}

/** Icône décorative : le sens est toujours porté par un texte ou un aria-label voisin. */
export function Icon({ name, size = 18 }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {paths[name]}
    </svg>
  );
}
