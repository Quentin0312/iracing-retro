/* Fichier généré par `npm run gen:types` depuis docs/schemas/full-race.schema.json. Ne pas modifier à la main. */

/**
 * Vidéo de la course entière (course_entiere.json)
 *
 * Écrit par la capture de la course entière (iretro.course_entiere) et mis à jour par la compression. Voir docs/format-course-entiere.md. Les fichiers 1.0 n'ont pas de champ « format » et ont « version »: 1.
 */
export interface FullRaceDoc {
  format?: 'iretro.full-race';
  /**
   * « majeur.mineur » ; version courante 1.3, toute 1.x se lit
   */
  version?: string | number;
  /**
   * Premier morceau, chemin relatif à iRacingRetro/
   */
  fichier: string;
  /**
   * Temps de session de la première image du premier morceau
   */
  debut_s?: number | null;
  /**
   * Temps de session à l'arrêt de la capture
   */
  fin_s?: number | null;
  /**
   * Caméra du début (la seule en 1.0)
   */
  camera?: string | null;
  car_number?: string | null;
  session_num?: number | null;
  /**
   * false : capture coupée (essai court, simulateur perdu), course à refilmer
   */
  complete?: boolean;
  segments: Segment[];
  /**
   * Caméras réellement filmées, dans l'ordre (1.1) ; null : une seule caméra, camera
   */
  camera_changes?:
    | {
        /**
         * Temps de session du changement
         */
        t: number;
        /**
         * Groupe de caméra iRacing
         */
        group: string;
        [k: string]: unknown | undefined;
      }[]
    | null;
  /**
   * Contrôle de la synchro en cours de vidéo par les changements de caméra (1.1) ; null s'il n'y en a pas eu
   */
  sync_check?: {
    checked: number;
    found: number;
    median_offset_s?: number | null;
    max_offset_s?: number | null;
    [k: string]: unknown | undefined;
  } | null;
  /**
   * Trous du replay (1.3) : le jeu s'est figé pendant la course, l'heure de session saute d'une image à la suivante et la vidéo continue
   */
  time_jumps?: {
    /**
     * Dernier instant de session avant le trou
     */
    from_s: number;
    /**
     * Premier instant de session après le trou
     */
    to_s: number;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
export interface Segment {
  fichier: string;
  /**
   * Temps de session de la première image du morceau ; null si inconnu
   */
  debut_s?: number | null;
  fin_s?: number | null;
  /**
   * Comment le premier morceau est daté
   */
  synchro?: 'coupe' | 'changements' | 'estimee';
  compresse?: boolean;
  /**
   * Vidéo d'origine gardée à la compression (--garder-original)
   */
  original?: string;
  /**
   * Vidéo d'origine que la compression doit encore supprimer, notée le temps de le faire (1.2)
   */
  original_to_delete?: string;
  [k: string]: unknown | undefined;
}
