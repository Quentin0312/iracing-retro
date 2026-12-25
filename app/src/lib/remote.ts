/** Vrai sur la page web privée (docs/acces-distance.md), faux dans l'appli : le PC marque l'interface qu'il y envoie. */
export const isRemote = typeof document !== 'undefined' && document.documentElement.dataset['remote'] !== undefined;
