/* Fichier généré par `npm run gen:types` depuis docs/schemas/pilotage.schema.json. Ne pas modifier à la main. */

/**
 * Pilotage virage par virage (courses/<course>/pilotage.json)
 *
 * Écrit par la télémétrie (iretro.telemetrie) : chaque passage dans chaque virage avec ses indicateurs de pilotage, et dans chaque virage mon meilleur passage comparé au pire. Mêmes virages et tours que analyse.json. Voir docs/format-telemetrie.md.
 */
export interface PilotageDoc {
  format: 'iretro.pilotage';
  /**
   * « majeur.mineur » ; version courante 1.3, toute 1.x se lit
   */
  version: string | number;
  race: string;
  computed?: {
    at?: string;
    tool?: string | null;
    telemetry_version?: string | null;
    [k: string]: unknown | undefined;
  };
  iracing?: {
    version?: string | null;
    source?: string | null;
    build?: string | null;
    sdk?: number | null;
    [k: string]: unknown | undefined;
  } | null;
  telemetry: {
    sources?: string[];
    rate_hz?: number | null;
    channels?: string[];
    [k: string]: unknown | undefined;
  };
  track_length_m: number;
  segmentation: {
    source: string;
    reference?: string | null;
    corners: {
      id: string;
      name?: string;
      start_pct: number;
      end_pct: number;
      apex_pct?: number | null;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  corners: {
    corner: string;
    name?: string;
    clean_passes: number;
    best: string | null;
    worst: string | null;
    median_brake_start_m?: number | null;
    median_min_speed_kmh?: number | null;
    median_full_throttle_m?: number | null;
    comparison: {
      a: string;
      b: string;
      deltas: {
        [k: string]: number | null | undefined;
      };
      time_delta_s?: (number | null)[];
      loss_before_apex_s?: number | null;
      loss_after_apex_s?: number | null;
      traces?: {
        a?: {
          x_m: number[];
          t_s: number[];
          [k: string]: unknown[] | number[] | undefined;
        };
        b?: {
          x_m: number[];
          t_s: number[];
          [k: string]: unknown[] | number[] | undefined;
        };
        [k: string]: unknown | undefined;
      };
      findings: string[];
      [k: string]: unknown | undefined;
    } | null;
    [k: string]: unknown | undefined;
  }[];
  passes: {
    id: string;
    corner: string;
    lap: number;
    start_s: number | null;
    end_s: number | null;
    time_s: number | null;
    clean: boolean;
    off_track?: boolean | null;
    pit?: boolean | null;
    entry_speed_kmh?: number | null;
    min_speed_kmh?: number | null;
    min_speed_m?: number | null;
    exit_speed_kmh?: number | null;
    braking?: {
      start_m?: number | null;
      end_m?: number | null;
      duration_s?: number | null;
      peak_pct?: number | null;
      mean_pct?: number | null;
      start_speed_kmh?: number | null;
      distance_m?: number | null;
      abs_s?: number | null;
      [k: string]: unknown | undefined;
    } | null;
    lift_m?: number | null;
    full_throttle_m?: number | null;
    full_throttle_share_pct?: number | null;
    coast_s?: number | null;
    min_gear?: number | null;
    max_steering_deg?: number | null;
    videos?: {
      source: string;
      id?: string | null;
      file: string;
      video_start_s: number;
      video_end_s: number;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  }[];
  /**
   * Mes techniques détectées, dans l'ordre du temps (depuis 1.1). null : fichier plus ancien, pas encore détectées
   */
  techniques?:
    | {
        /**
         * Type de moment ; noms affichés : docs/format-telemetrie.md
         */
        kind:
          | 'straight_braking'
          | 'trail_braking'
          | 'corner_braking'
          | 'light_braking'
          | 'clean_throttle'
          | 'hesitant_throttle'
          | 'lift'
          | 'coasting'
          | 'understeer'
          | 'oversteer'
          | 'four_wheel_drift'
          | 'brake_release_rotation'
          | 'spin'
          | 'wheel_lock'
          | 'partial_wheel_lock';
        /**
         * Famille : frein, accélérateur, équilibre
         */
        track: 'brake' | 'throttle' | 'balance';
        lap: number;
        /**
         * Tronçon de l'analyse où il commence
         */
        corner: string | null;
        /**
         * Temps de session
         */
        start_s: number;
        end_s: number;
        /**
         * Mètres depuis la ligne
         */
        start_m: number;
        /**
         * Mesures propres au type ; une mesure absente ne concerne pas ce type
         */
        measures: {
          /**
           * Pression de frein maximale du freinage
           */
          peak_pct?: number | null;
          /**
           * Temps pour y arriver
           */
          time_to_peak_s?: number | null;
          /**
           * Fois où le frein remonte pendant son relâchement
           */
          reapplied?: number;
          /**
           * Décélération tenue
           */
          decel_g?: number | null;
          /**
           * Au moins 90 % de ma décélération maximale de la course
           */
          at_limit?: boolean | null;
          /**
           * Pression au moment où la voiture commence à tourner
           */
          brake_at_turn_in_pct?: number | null;
          /**
           * Fin du frein par rapport au moment le plus chargé du virage ; négatif : avant
           */
          release_vs_max_load_s?: number | null;
          /**
           * Rotation au lâcher de frein : volant en moins que d'habitude pour la même courbe, au plus fort
           */
          max_missing_steering_deg?: number;
          /**
           * Vitesse à laquelle la voiture pivote, au plus fort (degrés par seconde)
           */
          max_yaw_rate_deg_s?: number;
          /**
           * Fois où l'accélérateur redescend pendant la reprise
           */
          drops?: number;
          /**
           * Temps de session de la première redescente ; null : aucune
           */
          first_drop_s?: number | null;
          /**
           * La reprise va jusqu'à la pleine charge
           */
          full?: boolean;
          /**
           * Accélérateur au plus bas
           */
          min_throttle_pct?: number | null;
          /**
           * Roues bloquées : avant gauche, avant droite, arrière gauche, arrière droite
           */
          wheels?: ('lf' | 'rf' | 'lr' | 'rr')[];
          /**
           * Écart de vitesse de la roue avec la voiture, au plus fort
           */
          max_slip_pct?: number | null;
          /**
           * Glisse de l'arrière au plus fort
           */
          max_rear_slip_deg?: number | null;
          /**
           * Ma glisse habituelle en virage sur cette course
           */
          usual_rear_slip_deg?: number | null;
          /**
           * Volant à l'opposé du virage
           */
          counter_steer?: boolean;
          /**
           * Volant en plus de mon habitude pour la même courbe
           */
          max_extra_steering_deg?: number | null;
          /**
           * Accélérateur moyen pendant la glisse
           */
          mean_throttle_pct?: number | null;
          [k: string]: unknown | undefined;
        };
        [k: string]: unknown | undefined;
      }[]
    | null;
  [k: string]: unknown | undefined;
}
