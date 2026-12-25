/* Fichier généré par `npm run gen:types` depuis docs/schemas/pc-view.schema.json. Ne pas modifier à la main. */

/**
 * Ce qu'il faut sur le PC pour analyser (GET /api/pc-check)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.pc_view. Pas un fichier : une réponse d'API, versionnée comme les formats. Voir docs/api.md.
 */
export interface PcViewDoc {
  format: 'iretro.pc-view';
  version: string;
  /**
   * Dans l'ordre de la page ; vide hors de Windows.
   */
  items: {
    id: 'iracing' | 'telemetry' | 'screen' | 'sound' | 'sound_free' | 'graphics';
    /**
     * null : Windows n'a pas répondu, on ne sait pas.
     */
    ok: boolean | null;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
