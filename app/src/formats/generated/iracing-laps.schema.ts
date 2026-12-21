/* Fichier généré par `npm run gen:types` depuis docs/schemas/iracing-laps.schema.json. Ne pas modifier à la main. */

/**
 * Verdict d'iRacing tour par tour (courses/<course>/iracing_laps.json)
 *
 * Écrit par iretro.iracing_laps à partir des résultats officiels d'iRacing (service de données : results/get, results/lap_data), lu par l'extraction. Voir docs/format-iracing-laps.md.
 */
export interface IracingLapsDoc {
  format: 'iretro.iracing-laps';
  /**
   * « majeur.mineur » ; version courante 1.0, toute 1.x se lit
   */
  version: string | number;
  subsession_id: number;
  /**
   * 0 = la course
   */
  simsession_number?: number;
  fetched_at?: string | null;
  source?: string | null;
  drivers: {
    /**
     * identifiant iRacing du pilote (UserID dans le replay)
     */
    cust_id: number;
    name?: string | null;
    /**
     * points d'incident de la course, officiels
     */
    incidents?: number | null;
    laps: Lap[];
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
export interface Lap {
  /**
   * numéro du tour chez iRacing (après un remorquage, il peut ne plus suivre celui du replay)
   */
  n: number;
  /**
   * passage de la ligne, en secondes de session (même horloge que le replay)
   */
  end_s?: number | null;
  /**
   * temps au tour officiel ; null si iRacing ne l'a pas chronométré
   */
  time_s: number | null;
  /**
   * champ flags brut d'iRacing (bits)
   */
  flags: number;
  /**
   * ce qu'iRacing a noté sur le tour : off_track, contact, car_contact, lost_control, pitted, invalid, tow, discontinuity, black_flag, first_lap, checkered...
   */
  events: string[];
  /**
   * iRacing a noté un incident sur ce tour (même 0x) : il ne compte pas pour son meilleur tour
   */
  incident: boolean;
  [k: string]: unknown | undefined;
}
