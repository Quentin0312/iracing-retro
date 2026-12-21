/* Fichier généré par `npm run gen:types` depuis docs/schemas/pilotage.schema.json. Ne pas modifier à la main. */

/**
 * Pilotage virage par virage (courses/<course>/pilotage.json)
 *
 * Écrit par la télémétrie (iretro.telemetrie) : chaque passage dans chaque virage avec ses indicateurs de pilotage, et dans chaque virage mon meilleur passage comparé au pire. Mêmes virages et tours que analyse.json. Voir docs/format-telemetrie.md.
 */
export interface PilotageDoc {
  format: 'iretro.pilotage';
  /**
   * « majeur.mineur » ; version courante 1.0, toute 1.x se lit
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
  [k: string]: unknown | undefined;
}
