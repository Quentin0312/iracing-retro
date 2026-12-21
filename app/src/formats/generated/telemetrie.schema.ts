/* Fichier généré par `npm run gen:types` depuis docs/schemas/telemetrie.schema.json. Ne pas modifier à la main. */

/**
 * Voies de ma voiture pendant la course (courses/<course>/telemetrie.json.gz)
 *
 * Écrit par la télémétrie (iretro.telemetrie) à partir des .ibt d'iRacing : session de course seulement, une valeur par enregistrement (1/60 s). Voir docs/format-telemetrie.md.
 */
export interface TelemetrieDoc {
  format: 'iretro.telemetrie';
  /**
   * « majeur.mineur » ; version courante 1.0, toute 1.x se lit
   */
  version: string | number;
  race: string;
  extracted?: {
    at?: string;
    [k: string]: unknown | undefined;
  };
  iracing?: {
    version?: string | null;
    source?: string | null;
    build?: string | null;
    sdk?: number | null;
    [k: string]: unknown | undefined;
  } | null;
  sources: {
    file: string;
    path?: string;
    size?: number;
    sha1: string;
    date?: string | null;
    records?: number;
    kept?: number;
    ibt_version?: number | null;
    [k: string]: unknown | undefined;
  }[];
  rate_hz: number | null;
  session_num: number | null;
  track: {
    id?: number | null;
    name?: string | null;
    config?: string | null;
    length_m?: number | null;
    [k: string]: unknown | undefined;
  };
  subsession_id?: number | null;
  car?: string | null;
  channels: {
    t: number[];
    lap_pct: (number | null)[];
    lap?: (number | null)[];
    speed_kmh?: (number | null)[];
    throttle?: (number | null)[];
    brake?: (number | null)[];
    clutch?: (number | null)[];
    steering_deg?: (number | null)[];
    gear?: (number | null)[];
    rpm?: (number | null)[];
    track_surface?: (number | null)[];
    on_pit_road?: (number | null)[];
    abs_active?: (number | null)[];
    lat_accel_g?: (number | null)[];
    long_accel_g?: (number | null)[];
    lat?: (number | null)[];
    lon?: (number | null)[];
    alt_m?: (number | null)[];
    fuel_l?: (number | null)[];
    [k: string]: unknown[] | number[] | (number | null)[] | undefined;
  };
  [k: string]: unknown | undefined;
}
