/* Fichier généré par `npm run gen:types` depuis docs/schemas/moments.schema.json. Ne pas modifier à la main. */

/**
 * Moments forts (moments.json)
 *
 * Écrit par le montage (iretro.highlights), à partir des événements d'events.json. Voir docs/format-moments.md. Les fichiers 1.0 n'ont pas de champ « format » et ont « version »: 1.
 */
export interface MomentsDoc {
  format: 'iretro.moments';
  /**
   * « majeur.mineur » ; version courante 1.3, toute 1.x se lit
   */
  version: string | number;
  iracing?: Iracing;
  player: {
    car_idx: number;
    name?: string | number | null;
    car_number?: string | null;
    [k: string]: unknown | undefined;
  };
  race: {
    session_num?: number | null;
    start_s: number;
    checkered_s?: number | null;
    finish_s?: number | null;
    laps?: number | null;
    ref_lap_s?: number | null;
    grid_position?: number | null;
    finish_position?: number | null;
    [k: string]: unknown | undefined;
  };
  moments: Moment[];
  clips: Clip[];
  /**
   * Plan de caméras de toute la course, filmé par la prise unique (1.2) ; null dans un fichier plus ancien.
   */
  race_camera_plan?: CameraShot[] | null;
  pit_stops?: {
    car_idx: number;
    entry_s: number;
    exit_s?: number | null;
    duration_s?: number | null;
    lap?: number | null;
    name?: string | null;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
export interface Iracing {
  version: string | null;
  source: 'WeekendInfo' | 'installation' | null;
  build: string | null;
  sdk: number | null;
  [k: string]: unknown | undefined;
}
export interface Moment {
  id: string;
  /**
   * depuis 1.3 : id de l'événement d'events.json dont vient le moment ; null dans un fichier plus ancien
   */
  event_id?: string | null;
  type: string;
  label?: string;
  start_s: number;
  end_s: number;
  peak_s: number;
  lap?: number | null;
  score: number;
  camera?: {
    role: string;
    group?: string | null;
    car_idx?: number | null;
    car_number?: string | null;
    [k: string]: unknown | undefined;
  };
  opponent?: {
    car_idx: number;
    name?: string | number | null;
    car_number?: string | null;
    [k: string]: unknown | undefined;
  } | null;
  position_before?: number | null;
  position_after?: number | null;
  slow_motion?: {
    from_s: number;
    to_s: number;
    [k: string]: unknown | undefined;
  }[];
  tags?: string[];
  details?: {
    [k: string]: unknown | undefined;
  };
  description?: string;
  [k: string]: unknown | undefined;
}
export interface Clip {
  id: string;
  start_s: number;
  end_s: number;
  duration_s?: number;
  score?: number;
  moments: string[];
  camera_plan?: CameraShot[];
  slow_motion?: {
    from_s: number;
    to_s: number;
    [k: string]: unknown | undefined;
  }[];
  overlay?: {
    t: number;
    position?: number | null;
    lap?: number | null;
    gap_ahead_s?: number | null;
    ahead?: string | null;
    gap_behind_s?: number | null;
    behind?: string | null;
    /**
     * Place de cette voiture, seulement quand ce n'est pas la mienne plus ou moins un
     */
    ahead_position?: number;
    /**
     * Place de cette voiture, seulement quand ce n'est pas la mienne plus ou moins un
     */
    behind_position?: number;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
/**
 * Un plan de caméra : de from_s à to_s (temps de session), rôle (chase, chase_back) et groupe iRacing filmé.
 */
export interface CameraShot {
  from_s: number;
  to_s: number;
  role: string;
  group?: string | null;
  [k: string]: unknown | undefined;
}
