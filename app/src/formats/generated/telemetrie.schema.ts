/* Fichier généré par `npm run gen:types` depuis docs/schemas/telemetrie.schema.json. Ne pas modifier à la main. */

/**
 * Voies de ma voiture pendant la course (courses/<course>/telemetrie.json.gz)
 *
 * Écrit par la télémétrie (iretro.telemetrie) à partir des .ibt d'iRacing : session de course seulement, une valeur par enregistrement (1/60 s). Voir docs/format-telemetrie.md.
 */
export interface TelemetrieDoc {
  format: 'iretro.telemetrie';
  /**
   * « majeur.mineur » ; version courante 1.4, toute 1.x se lit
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
  /**
   * De quelle voiture il s'agit, à quelle version de sa physique (depuis 1.3)
   */
  vehicle?: {
    /**
     * CarID d'iRacing
     */
    id?: number | null;
    /**
     * Dossier de la voiture chez iRacing
     */
    path?: string | null;
    /**
     * Version de la voiture (DriverCarVersion)
     */
    version?: string | null;
    /**
     * Catégorie de la session (Formula, SportsCar…)
     */
    category?: string | null;
    /**
     * Part du poids sur l'avant, d'après la feuille de réglages
     */
    front_weight?: number | null;
    [k: string]: unknown | undefined;
  } | null;
  channels: {
    t: number[];
    lap_pct: (number | null)[];
    lap?: (number | null)[];
    /**
     * Points d'incident de ma voiture depuis le début de la session (1.2)
     */
    incident_count?: (number | null)[];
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
    /**
     * YawRate du .ibt (depuis 1.1)
     */
    yaw_rate_deg_s?: (number | null)[];
    /**
     * VelocityX du .ibt (depuis 1.1)
     */
    velocity_x_ms?: (number | null)[];
    /**
     * VelocityY du .ibt (depuis 1.1)
     */
    velocity_y_ms?: (number | null)[];
    /**
     * LFspeed du .ibt (depuis 1.1)
     */
    lf_speed_kmh?: (number | null)[];
    /**
     * RFspeed du .ibt (depuis 1.1)
     */
    rf_speed_kmh?: (number | null)[];
    /**
     * LRspeed du .ibt (depuis 1.1)
     */
    lr_speed_kmh?: (number | null)[];
    /**
     * RRspeed du .ibt (depuis 1.1)
     */
    rr_speed_kmh?: (number | null)[];
    /**
     * LFbrakeLinePress du .ibt (depuis 1.1)
     */
    lf_brake_bar?: (number | null)[];
    /**
     * RFbrakeLinePress du .ibt (depuis 1.1)
     */
    rf_brake_bar?: (number | null)[];
    /**
     * LRbrakeLinePress du .ibt (depuis 1.1)
     */
    lr_brake_bar?: (number | null)[];
    /**
     * RRbrakeLinePress du .ibt (depuis 1.1)
     */
    rr_brake_bar?: (number | null)[];
    /**
     * VertAccel du .ibt (depuis 1.3)
     */
    vert_accel_g?: (number | null)[];
    /**
     * Pitch du .ibt (depuis 1.3)
     */
    pitch_deg?: (number | null)[];
    /**
     * Roll du .ibt (depuis 1.3)
     */
    roll_deg?: (number | null)[];
    /**
     * PlayerTrackSurfaceMaterial du .ibt (depuis 1.3)
     */
    surface_material?: (number | null)[];
    /**
     * LFrideHeight du .ibt (depuis 1.4)
     */
    lf_height_mm?: (number | null)[];
    /**
     * RFrideHeight du .ibt (depuis 1.4)
     */
    rf_height_mm?: (number | null)[];
    /**
     * LRrideHeight du .ibt (depuis 1.4)
     */
    lr_height_mm?: (number | null)[];
    /**
     * RRrideHeight du .ibt (depuis 1.4)
     */
    rr_height_mm?: (number | null)[];
    [k: string]: unknown[] | number[] | (number | null)[] | undefined;
  };
  [k: string]: unknown | undefined;
}
