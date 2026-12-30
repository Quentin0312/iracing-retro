/* Fichier généré par `npm run gen:types` depuis docs/schemas/track-photo.schema.json. Ne pas modifier à la main. */

/**
 * La photo d'un circuit vu d'au-dessus (circuits/<id>/photo.json)
 *
 * Écrit par iretro.driven_lap.photo, à partir d'une photo prise dans le replay, circuit vide. Voir docs/format-tour.md.
 */
export interface TrackPhotoDoc {
  format: 'iretro.track-photo';
  /**
   * « majeur.mineur » ; version courante 1.0, toute 1.x se lit
   */
  version: string;
  /**
   * quand et avec quelle version du code
   */
  computed?: {
    at?: string;
    tool?: string | null;
    [k: string]: unknown | undefined;
  };
  track: {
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
  };
  /**
   * tout le circuit d'abord, puis des morceaux plus fins ; le nord en haut, transparent là où rien n'est filmé
   *
   * @minItems 1
   */
  pictures: [
    {
      /**
       * le fichier, à partir du dossier de celui-ci ; jamais le même chemin d'une photo à l'autre
       */
      image: string;
      /**
       * place du bord gauche : mètres vers l'est
       */
      left_m: number;
      /**
       * place du bord haut : mètres vers le nord
       */
      top_m: number;
      /**
       * ce que l'image couvre, en mètres
       */
      width_m: number;
      height_m: number;
      /**
       * finesse de l'image : mètres par pixel
       */
      m_per_px: number;
      [k: string]: unknown | undefined;
    },
    ...{
      /**
       * le fichier, à partir du dossier de celui-ci ; jamais le même chemin d'une photo à l'autre
       */
      image: string;
      /**
       * place du bord gauche : mètres vers l'est
       */
      left_m: number;
      /**
       * place du bord haut : mètres vers le nord
       */
      top_m: number;
      /**
       * ce que l'image couvre, en mètres
       */
      width_m: number;
      height_m: number;
      /**
       * finesse de l'image : mètres par pixel
       */
      m_per_px: number;
      [k: string]: unknown | undefined;
    }[]
  ];
  [k: string]: unknown | undefined;
}
