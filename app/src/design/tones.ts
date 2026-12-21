/** Sens d'une couleur : vert = gagné, rouge = perdu, sinon neutre. Rien d'autre. */
export type Tone = 'gain' | 'loss' | 'neutral';

/**
 * Couleur d'un repère d'événement (carte, frise, graphique) : celle d'un écart, ou `incident` pour mes
 * erreurs, sorties de piste et incidents, en jaune comme le drapeau, pour ne pas les confondre avec un
 * dépassement subi (rouge).
 */
export type MarkTone = Tone | 'incident';

/**
 * Couleur d'une série de graphique (jetons --color-series-*). `reference` : la série à laquelle je
 * me compare (le vainqueur), en ambre, à fixer explicitement ; elle n'est jamais attribuée d'office.
 */
export type SeriesTone = 'main' | 'blue' | 'amber' | 'purple' | 'reference';

/** Ordre fixe des séries : la couleur suit la série, jamais son rang après un filtre. */
export const SERIES_TONES: readonly SeriesTone[] = ['main', 'blue', 'amber', 'purple'];
