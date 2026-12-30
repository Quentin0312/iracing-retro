/* Fichier généré par `npm run gen:types` depuis docs/schemas/car-frames.schema.json. Ne pas modifier à la main. */

/**
 * Ligne d'un relevé des voitures (car_frames.jsonl.gz)
 *
 * Chaque ligne du relevé est un objet JSON validé par ce schéma, distingué par « type ». Voir docs/format-car-frames.md.
 */
export type CarFramesDoc = Header | Frames;

export interface Header {
  type: 'header';
  format: 'iretro.car-frames';
  version: string;
  iracing: Iracing;
  /**
   * session de course du replay (SessionNum)
   */
  session_num: number;
  /**
   * images du replay par seconde de course
   */
  rate_hz: 60;
  [k: string]: unknown | undefined;
}
export interface Iracing {
  version: string | null;
  source: 'WeekendInfo' | 'installation' | null;
  build: string | null;
  sdk: number | null;
  [k: string]: unknown | undefined;
}
export interface Frames {
  type: 'frames';
  /**
   * numéro de chaque image du replay (ReplayFrameNum) : c'est lui qui la date
   */
  frame: number[];
  /**
   * temps de session lu avec l'image, parfois en retard d'une image ou plus
   */
  t: (number | null)[];
  /**
   * par CarIdx, les voitures dans le décor pendant ces images ; une valeur par image
   */
  cars: {
    [k: string]: Car | undefined;
  };
  [k: string]: unknown | undefined;
}
export interface Car {
  /**
   * avancement sur le tour, de 0 à 1 ; -1 hors du décor
   */
  lap_pct: (number | null)[];
  /**
   * volant en degrés, positif à gauche
   */
  steering_deg?: (number | null)[];
  /**
   * rapport ; 0 point mort, -1 marche arrière ou hors du décor
   */
  gear?: number[];
  /**
   * -1 hors du décor, 0 hors piste, 1 à son stand, 2 voie des stands, 3 en piste
   */
  track_surface?: number[];
  /**
   * tour en cours ; -1 hors du décor
   */
  lap?: number[];
  [k: string]: unknown | undefined;
}
