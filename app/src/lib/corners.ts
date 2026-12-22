// Écriture d'un virage : sur une carte, son numéro seul (« 7 ») ; dans une phrase ou un titre, son vrai
// nom, ou « virage 7 » quand il n'en a pas. Jamais « V7 » à l'écran.

/** Numéro d'un virage du découpage : « V7 » donne « 7 ». */
export function cornerNumber(id: string): string {
  return id.replace(/^V(?=\d+$)/, '');
}

/** Le virage nommé seul : son vrai nom, sinon « virage 7 ». Le serveur donne l'identifiant à défaut de nom. */
export function cornerName(id: string, name?: string | null): string {
  return name && name !== id ? name : `virage ${cornerNumber(id)}`;
}

/** Le même après une action : « à Lodge », « au virage 7 ». */
export function atCorner(id: string, name?: string | null): string {
  return name && name !== id ? `à ${name}` : `au virage ${cornerNumber(id)}`;
}

/** En tête d'une phrase : « Lodge », « Virage 7 ». */
export function cornerHeading(id: string, name?: string | null): string {
  const text = cornerName(id, name);
  return text.charAt(0).toUpperCase() + text.slice(1);
}
