// Icônes en SVG dessinées au trait : jamais d'emoji ni de caractère spécial (rendu variable selon l'écran).
import type { ReactElement } from 'react';

export type IconName = 'menu' | 'chevron-down' | 'home' | 'list' | 'calendar' | 'trend' | 'clock' | 'info' | 'play' | 'pause' | 'arrow-right' | 'arrow-left' | 'fullscreen' | 'close' | 'moments' | 'star' | 'star-filled' | 'flag' | 'climb' | 'side-by-side' | 'laps' | 'corner' | 'car' | 'battle' | 'driver' | 'previous' | 'next' | 'volume' | 'muted' | 'wind' | 'track' | 'air' | 'rain' | 'sky-clear' | 'sky-partly-cloudy' | 'sky-mostly-cloudy' | 'sky-overcast' | 'layers' | 'distance' | 'download' | 'filter' | 'power' | 'retry' | 'warning' | 'share' | 'check' | 'attack' | 'defense' | 'steering-wheel' | 'zoom-out';

const paths: Record<IconName, ReactElement> = {
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  'chevron-down': <path d="M7 10l5 5 5-5" />,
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
  warning: <path d="M12 4 21 19.5H3zM12 10v4.5M12 17h.01" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  'zoom-out': <path d="M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.3 15.3 20 20M7.6 10.5h5.8" />,
  star: <path d="M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.7-5.1-2.7-5.1 2.7 1-5.7-4.1-4 5.7-.8z" />,
  'star-filled': <path d="M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.7-5.1-2.7-5.1 2.7 1-5.7-4.1-4 5.7-.8z" fill="currentColor" />,
  // Drapeau à damier : le dernier tour, l'arrivée.
  flag: <path d="M5 21V4M5 4.5h14v9H5M9.7 4.5v9M14.3 4.5v9M5 9h14" />,
  climb: <path d="M6 12l6-6 6 6M6 18.5l6-6 6 6" />,
  // Deux voitures à la même hauteur, vues de dessus.
  'side-by-side': <path d="M2.9 4a2.1 2 0 0 1 4.2 0v16a2.1 2 0 0 1-4.2 0zM0 5h2.2v4.6h-2.2zM0 14.4h2.2v4.6h-2.2zM7.8 5h2.2v4.6h-2.2zM7.8 14.4h2.2v4.6h-2.2zM16.9 4a2.1 2 0 0 1 4.2 0v16a2.1 2 0 0 1-4.2 0zM14 5h2.2v4.6h-2.2zM14 14.4h2.2v4.6h-2.2zM21.8 5h2.2v4.6h-2.2zM21.8 14.4h2.2v4.6h-2.2z" fill="currentColor" stroke="none" />,
  laps: <path d="M19.5 12a7.5 7.5 0 1 1-2.3-5.4M19.5 3.5v4h-4" />,
  // La barre d'une bataille dans la frise.
  battle: <path d="M4 12h16" strokeWidth={6} />,
  // Un casque : le niveau de l'autre pilote.
  driver: <path d="M4 14.5a8 8 0 0 1 16 0V18a1.5 1.5 0 0 1-1.5 1.5h-9L4 16.5zM20 12h-7.5a2 2 0 0 0 0 4H20" />,
  corner: <path d="M6 20v-7a6 6 0 0 1 6-6h7M15.5 3.5L19 7l-3.5 3.5" />,
  // Une voiture vue de dessus, qui va vers la droite.
  car: <path d="M1 7.5h2.2V10H6l1.5-1.2h6L16 10.6l6.5.6v1.6l-6.5.6-2.5 1.8h-6L6 14H3.2v2.5H1zM4 5h5.2v3H4zM15.5 5.4h4.4v2.7h-4.4zM4 16h5.2v3H4zM15.5 15.9h4.4v2.7h-4.4z" fill="currentColor" stroke="none" />,
  wind: <path d="M3 8.5h10.5a2.5 2.5 0 1 0-2.5-2.5M3 12.5h15a2.8 2.8 0 1 1-2.8 2.8M3 16.5h7" />,
  // La piste : la route qui s'éloigne, avec sa ligne médiane.
  track: <path d="M3 21 8 3h8l5 18zM12 6.5v2M12 11.5v3M12 17.5v2" />,
  air: <path d="M10 13.5V5a2 2 0 0 1 4 0v8.5a4.5 4.5 0 1 1-4 0zM12 11v6" />,
  rain: <path d="M12 3s-6 7-6 11.5a6 6 0 0 0 12 0C18 10 12 3 12 3z" />,
  // Le ciel : plus il est couvert, plus le nuage cache le soleil.
  'sky-clear': (
    <g stroke="var(--color-sun)">
      <circle cx={12} cy={12} r={4.2} fill="var(--color-sun)" />
      <path d="M12 2.5v2.3M12 19.2v2.3M2.5 12h2.3M19.2 12h2.3M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6" />
    </g>
  ),
  'sky-partly-cloudy': (
    <>
      <g stroke="var(--color-sun)">
        <path d="M6.9 13.1A4.3 4.3 0 1 1 13.7 9.3A5.8 5.8 0 0 0 9.2 12.2A4.8 4.8 0 0 0 6.9 13.1z" fill="var(--color-sun)" />
        <path d="M9.5 1.8v2M1.8 9.5h2M4 4l1.5 1.5M15 4l-1.5 1.5M4 15l1.2-1.2" />
      </g>
      <path d="M11 20.5a3.3 3.3 0 0 1-.3-6.6 4.3 4.3 0 0 1 8.2 1 2.9 2.9 0 0 1-.4 5.6z" />
    </>
  ),
  'sky-mostly-cloudy': (
    <>
      <g stroke="var(--color-sun)">
        <path d="M14.6 6.2a3.2 3.2 0 0 1 5 3.9A8 8 0 0 0 14.6 6.2z" fill="var(--color-sun)" />
        <path d="M17 1.3v.9M21.4 3.8l-.7.6M23 8.4h-.9" />
      </g>
      <path d="M6.5 20a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.4 1.4A3.9 3.9 0 0 1 17 20z" />
    </>
  ),
  'sky-overcast': <path d="M6.5 19a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.4 1.4A3.9 3.9 0 0 1 17 19z" fill="currentColor" />,
  download: <path d="M12 4v11M7 10.5l5 5 5-5M5 20h14" />,
  // Des réglettes : les filtres, comme dans les applis de téléphone.
  filter: <path d="M4 7h9M19 7h1M4 17h1M11 17h9M16 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM8 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z" />,
  power: <path d="M12 3.5v8.5M7.2 6.8a7.5 7.5 0 1 0 9.6 0" />,
  retry: <path d="M19.5 12a7.5 7.5 0 1 1-2.3-5.4M19.5 3.5v4.2h-4.2" />,
  share: <path d="M12 15.5V3.5M7 8l5-5 5 5M7.5 11.5H5v9h14v-9h-2.5" />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  previous: <path d="M6 5.5v13M18.5 5.5v13L9 12z" fill="currentColor" />,
  next: <path d="M18 5.5v13M5.5 5.5v13L15 12z" fill="currentColor" />,
  volume: <path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" />,
  muted: <path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4zM15.5 9.5l5 5M20.5 9.5l-5 5" />,
  // Un volant droit ; qui l'emploie le tourne de l'angle du pilote.
  'steering-wheel': <path d="M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17zM12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM3.6 11.2 10 12M20.4 11.2 14 12M12 14v6.5" />,
  // Un trajet, d'un point à un autre : la distance parcourue.
  distance: <path d="M6 20.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM18 8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM8.5 18H16a3 3 0 0 0 0-6H8a3 3 0 0 1 0-6h7.5" />,
  // Des feuilles empilées : ce qui est posé sur la vidéo.
  layers: <path d="M12 3.5l9 4.8-9 4.8-9-4.8zM3 12.6l9 4.8 9-4.8M3 16.4l9 4.8 9-4.8" />,
  // Mes moments : les formes de la frise (triangle, losange) sur la ligne du temps.
  moments: <path d="M3 20h18M4 16l3.5-6 3.5 6zM17 8.5l3.5 3.5-3.5 3.5-3.5-3.5z" />,
  // Une épée : j'attaque ; un bouclier : je défends. Creux ou pleins selon le remplissage donné par qui les pose.
  attack: <path d="M20.5 3.5h-4.6l-7.6 8.3 3.9 3.9 8.3-7.6zM5.2 11.2l7.6 7.6M8.6 15.4L4 20" />,
  defense: <path d="M12 2.5l7.5 2.8v6c0 4.7-3 8.2-7.5 10.2-4.5-2-7.5-5.5-7.5-10.2v-6z" />,
};

export interface IconProps {
  name: IconName;
  /** Côté en pixels. */
  size?: number;
}

/** Icône décorative : le sens est toujours porté par un texte ou un aria-label voisin. */
/** Le dessin seul d'une icône (grille de 24), à placer dans un SVG existant. */
export function iconShape(name: IconName): ReactElement {
  return paths[name];
}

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
