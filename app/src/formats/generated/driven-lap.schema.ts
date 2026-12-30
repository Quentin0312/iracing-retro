/* Fichier généré par `npm run gen:types` depuis docs/schemas/driven-lap.schema.json. Ne pas modifier à la main. */

/**
 * Des tours vus de près : trajectoire, pédales, rapports, techniques (driven_lap.json, seen_laps.json)
 *
 * driven_lap.json est écrit par iretro.driven_lap (mon meilleur tour), seen_laps.json par iretro.seen_laps (un tour lu dans le replay). Voir docs/format-tour.md.
 */
export interface DrivenLapDoc {
  format: 'iretro.driven-lap';
  /**
   * « majeur.mineur » ; version courante 1.1, toute 1.x se lit
   */
  version: string;
  /**
   * identifiant de la course
   */
  race: string;
  computed?: {
    at?: string;
    tool?: string | null;
    [k: string]: unknown | undefined;
  };
  track: Track;
  /**
   * avancement entre deux valeurs d'une colonne ; la première est sur la ligne
   */
  step_m: number;
  /**
   * vide si je n'ai pas de tour propre
   */
  laps: Lap[];
  [k: string]: unknown | undefined;
}
export interface Track {
  /**
   * numéro du circuit chez iRacing (TrackID)
   */
  id: number | null;
  name?: string | null;
  config?: string | null;
  /**
   * longueur du tour, en avancement
   */
  length_m: number;
  /**
   * latitude et longitude qu'iRacing donne comme celles du circuit (TrackLatitude, TrackLongitude) : x_m et y_m se comptent de là
   *
   * @minItems 2
   * @maxItems 2
   */
  origin: [number, number];
  [k: string]: unknown | undefined;
}
/**
 * un tour, dont chaque colonne a une valeur tous les step_m mètres d'avancement depuis la ligne
 */
export interface Lap {
  /**
   * numéro de la voiture dans la session
   */
  car_idx: number;
  /**
   * ma voiture
   */
  me: boolean;
  /**
   * all : avec tout ce qui existe pour ma voiture ; any_car : seulement ce qu'un replay donne de n'importe quelle voiture
   */
  data: 'all' | 'any_car';
  /**
   * numéro du tour, comme dans course.json
   */
  lap: number;
  /**
   * début du tour, en secondes de session
   */
  start_s: number;
  /**
   * temps au tour
   */
  time_s: number;
  /**
   * temps depuis le début du tour
   */
  t_s: (number | null)[] | null;
  /**
   * vers l'est
   */
  x_m: (number | null)[] | null;
  /**
   * vers le nord
   */
  y_m: (number | null)[] | null;
  /**
   * vitesse
   */
  speed_kmh: (number | null)[] | null;
  /**
   * accélérateur, de 0 à 1 ; null s'il n'est pas connu
   */
  throttle: (number | null)[] | null;
  /**
   * frein, de 0 à 1
   */
  brake: (number | null)[] | null;
  /**
   * volant, positif à gauche
   */
  steering_deg: (number | null)[] | null;
  /**
   * ce que fait le pilote de ses pédales, sans trou sur tout le tour
   */
  phases: {
    /**
     * throttle : il appuie ou tient ; off_throttle : il relâche l'accélérateur, même en partie ; braking : il freine ; trail_braking : il relâche le frein en tournant ; null : pas connu
     */
    kind: 'throttle' | 'off_throttle' | 'braking' | 'trail_braking' | null;
    from_m: number;
    to_m: number;
    [k: string]: unknown | undefined;
  }[];
  gears: {
    gear: number;
    from_m: number;
    to_m: number;
    [k: string]: unknown | undefined;
  }[];
  /**
   * techniques du pilote pendant ce tour, dans l'ordre où elles commencent ; plusieurs peuvent se recouvrir
   */
  techniques: {
    /**
     * type d'une technique de pilotage.json (docs/format-telemetrie.md)
     */
    kind: string;
    /**
     * identifiant du virage où elle commence ; null sans découpage
     */
    corner: string | null;
    from_m: number;
    to_m: number;
    duration_s: number;
    /**
     * les mesures de la technique, celles de pilotage.json
     */
    measures: {
      [k: string]: unknown | undefined;
    };
    [k: string]: unknown | undefined;
  }[];
  /**
   * le film de ce tour, vu de derrière la voiture ; null ou absent s'il n'a pas été filmé, et pour le mien, qui est dans la course entière (1.1)
   */
  video?: null | {
    /**
     * chemin relatif à iRacingRetro/
     */
    path: string;
    /**
     * temps de session de la première image
     */
    start_s: number;
    /**
     * temps de session de la dernière image
     */
    end_s: number;
    [k: string]: unknown | undefined;
  };
  [k: string]: unknown | undefined;
}
