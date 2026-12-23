/* Fichier généré par `npm run gen:types` depuis docs/schemas/analysis-settings.schema.json. Ne pas modifier à la main. */

/**
 * Réglages de l'analyse de chaque nuit (lot/analysis_settings.json)
 *
 * Écrit par le serveur local quand Quentin règle la page Analyses, lu par lui et par iretro.planification. Voir docs/format-analyses.md.
 */
export interface AnalysisSettingsDoc {
  format: 'iretro.analysis-settings';
  version: string;
  /**
   * Analyser chaque nuit.
   */
  nightly: boolean;
  /**
   * Heure de lancement, HH:MM.
   */
  time: string;
  /**
   * Éteindre le PC à la fin de l'analyse de la nuit.
   */
  shutdown: boolean;
  /**
   * Depuis 1.1 : depuis quand l'analyse de chaque nuit a ce réglage (heure du PC, sans fuseau) ; les nuits d'avant ne sont jamais dites sautées.
   */
  since?: string;
  [k: string]: unknown | undefined;
}
