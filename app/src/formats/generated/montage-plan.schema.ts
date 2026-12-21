/* Fichier généré par `npm run gen:types` depuis docs/schemas/montage-plan.schema.json. Ne pas modifier à la main. */

/**
 * Plan de montage (courses/<course>/clips/plan.json)
 *
 * Écrit par le plan de montage (iretro.plan_montage, retro), lu par le montage (iretro.montage). Les premiers plans notaient "version": 1 sans champ format. Voir docs/format-montage.md.
 */
export interface MontagePlanDoc {
  format?: 'iretro.montage-plan';
  version: string | number;
  /**
   * Facultatif : tours_total, serie, circuit, date ; tout autre champ est ignoré.
   */
  course?: {
    tours_total?: number | null;
    [k: string]: unknown | undefined;
  };
  /**
   * @minItems 1
   */
  moments: [
    {
      clip: string;
      type?: string;
      titre?: string;
      note?: string;
      clip_debut_session_s?: number | null;
      debut_s?: number | null;
      fin_s?: number | null;
      ralentis?: {
        debut_s: number;
        fin_s: number;
        facteur: number;
        [k: string]: unknown | undefined;
      }[];
      donnees?: {
        t: number;
        position?: number;
        tour?: number;
        ecart_devant_s?: number;
        devant?: string;
        ecart_derriere_s?: number;
        derriere?: string;
        [k: string]: unknown | undefined;
      }[];
      [k: string]: unknown | undefined;
    },
    ...{
      clip: string;
      type?: string;
      titre?: string;
      note?: string;
      clip_debut_session_s?: number | null;
      debut_s?: number | null;
      fin_s?: number | null;
      ralentis?: {
        debut_s: number;
        fin_s: number;
        facteur: number;
        [k: string]: unknown | undefined;
      }[];
      donnees?: {
        t: number;
        position?: number;
        tour?: number;
        ecart_devant_s?: number;
        devant?: string;
        ecart_derriere_s?: number;
        derriere?: string;
        [k: string]: unknown | undefined;
      }[];
      [k: string]: unknown | undefined;
    }[]
  ];
  [k: string]: unknown | undefined;
}
