import { useCallback, useSyncExternalStore } from 'react';

function subscribe(onChange: () => void): () => void {
  window.addEventListener('hashchange', onChange);
  return () => window.removeEventListener('hashchange', onChange);
}

const read = () => window.location.hash.replace(/^#\/?/, '');

/**
 * Page courante, portée par l'adresse (« #/progression », « #/course/oulton_park8 ») : marche pareil
 * dans Electron (file://) et dans un navigateur, sans serveur. Le morceau après la page est son
 * paramètre (la course ouverte), `null` s'il n'y en a pas.
 */
export function useHashRoute<Route extends string>(
  routes: readonly Route[],
  fallback: Route,
): [Route, (route: Route, param?: string) => void, string | null] {
  const hash = useSyncExternalStore(subscribe, read);
  const [head = '', ...rest] = hash.split('/');
  const route = routes.find((candidate) => candidate === head) ?? fallback;
  const param = route === head && rest.length > 0 ? decodeURIComponent(rest.join('/')) : null;
  const navigate = useCallback((next: Route, nextParam?: string) => {
    window.location.hash = nextParam === undefined ? `/${next}` : `/${next}/${encodeURIComponent(nextParam)}`;
  }, []);
  return [route, navigate, param];
}
