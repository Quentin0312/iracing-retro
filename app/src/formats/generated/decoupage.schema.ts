/* Fichier généré par `npm run gen:types` depuis docs/schemas/decoupage.schema.json. Ne pas modifier à la main. */

/**
 * Virages de référence d'un circuit (circuits/<id>/decoupage.json)
 *
 * Écrit par l'analyse de performance (iretro.perf) la première fois qu'un circuit est découpé, réutilisé ensuite pour que les virages gardent leurs numéros. Voir docs/format-analyse.md.
 */
export interface DecoupageDoc {
  format: 'iretro.decoupage';
  /**
   * « majeur.mineur » ; version courante 1.0, toute 1.x se lit
   */
  version: string | number;
  circuit_id?: number | null;
  circuit?: string | null;
  configuration?: string | null;
  longueur_m?: number | null;
  source?: string | null;
  depuis_course?: string | null;
  cree_le?: string | null;
  /**
   * @minItems 1
   */
  virages: [Virage, ...Virage[]];
  [k: string]: unknown | undefined;
}
export interface Virage {
  id: string;
  nom?: string | null;
  debut_pct: number;
  fin_pct: number;
  apex_pct?: number | null;
  vitesse_apex_kmh?: number | null;
  vitesse_max_avant_kmh?: number | null;
  carte?:
    | number[]
    | {
        [k: string]: unknown | undefined;
      }
    | null;
  [k: string]: unknown | undefined;
}
