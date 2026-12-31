/* Fichier généré par `npm run gen:types` depuis docs/schemas/batch-state.schema.json. Ne pas modifier à la main. */

/**
 * État du lot de nuit (lot/etat.json)
 *
 * Où en est chaque replay. Écrit par le lot (iretro.lot), lu par la page Analyses par iretro.batch_state. Les premiers fichiers n'ont pas de champ format et notent "version": 1. Voir docs/format-lot-etat.md.
 */
export interface BatchStateDoc {
  format?: 'iretro.batch-state';
  version: string | number;
  /**
   * Début du dernier lot complet (heure locale ISO, sans fuseau) ; null avant le premier.
   */
  dernier_lot: string | null;
  /**
   * Une entrée par fichier de replay (nom avec .rpy).
   */
  replays: {
    [k: string]:
      | {
          statut?: 'en_cours' | 'fait' | 'echec' | 'abandonne' | 'spectateur' | 'sans_course' | 'doublon';
          essais: number;
          /**
           * Début du dernier essai (heure locale ISO).
           */
          dernier_essai?: string | null;
          duree_min?: number | null;
          erreur?: string;
          /**
           * Résultat de chaque étape : archive, retro, course, compression, extraction, analyse, comparaison, telemetrie, tour, evenements, plus_rapide.
           */
          etapes: {
            [k: string]: 'ok' | 'echec' | 'ignoree' | 'module absent' | undefined;
          };
          progress?: {
            current: string | null;
            current_since: string | null;
            finished: {
              [k: string]: string | undefined;
            };
            [k: string]: unknown | undefined;
          };
          [k: string]: unknown | undefined;
        }
      | undefined;
  };
  [k: string]: unknown | undefined;
}
