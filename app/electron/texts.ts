// Les mêmes mots que la page Analyses (src/lib/analyses.ts et format.ts) : src/lib/trayTexts.test.ts vérifie qu'ils ne divergent pas.
export const STEPS: Record<string, string> = {
  archive: 'Copie de la course',
  capture: 'Filmage dans iRacing',
  compression: 'Compression de la vidéo',
  extraction: 'Lecture des données',
  analyse: 'Calcul de l’analyse',
  telemetrie: 'Lecture de la télémétrie',
  plus_rapide: 'Filmage du pilote le plus rapide',
};
export const REASONS: Record<string, string> = {
  copy: 'le replay n’a pas pu être copié',
  filming: 'iRacing n’a pas pu filmer la course',
  compression: 'la vidéo n’a pas pu être compressée',
  data: 'les données n’ont pas pu être calculées',
  unknown: 'l’analyse s’est interrompue',
};
export const trackName = (track: string | null): string => track?.replace(/ Circuit$/, '') ?? 'Course';
