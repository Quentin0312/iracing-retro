// Accès aux données : tout passe par le serveur local (python -m iretro.server), qui lit iRacingRetro/
// par iretro.formats. En développement, Vite relaie /api et /media vers lui (vite.config.ts) ; une fois
// construite, l'interface est servie par lui, y compris dans la fenêtre de l'appli : même adresse,
// donc des chemins relatifs. Sur la page web privée (docs/acces-distance.md), le serveur du VPS répond aux mêmes adresses.
import { useEffect, useState } from 'react';
import { isRemote } from './remote';
import { signedOut } from './session';
import type { AnalysesViewDoc, IndexDoc, MomentsViewDoc, PcViewDoc, RaceViewDoc, SemaineDoc, SettingsViewDoc, WeekListDoc, WeekViewDoc } from '@/formats/generated';

/** Adresse d'une vidéo, d'après son chemin relatif à iRacingRetro/. */
export function mediaUrl(path: string): string {
  return `/media/${path.split('/').map(encodeURIComponent).join('/')}`;
}

/** Pourquoi une donnée manque : serveur injoignable, donnée absente (404) ou illisible. */
export type ErrorKind = 'offline' | 'missing' | 'unreadable';

class ApiError extends Error {
  constructor(
    readonly kind: ErrorKind,
    message: string,
  ) {
    super(message);
  }
}

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { signal });
  } catch (error) {
    throw new ApiError('offline', error instanceof Error ? error.message : String(error));
  }
  if (response.status === 401) signedOut();
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new ApiError(response.status === 404 ? 'missing' : 'unreadable', body?.error ?? `réponse ${response.status}`);
  }
  return (await response.json()) as T;
}

export type Resource<T> =
  | { status: 'loading' }
  | { status: 'error'; kind: ErrorKind; message: string }
  | { status: 'ready'; data: T };

/** `keepLoaded` : une remise à jour qui échoue laisse en place les données déjà montrées. */
function useResource<T>(path: string | null, reloadToken = 0, keepLoaded = false): Resource<T> {
  const [state, setState] = useState<{ path: string | null; resource: Resource<T> }>({ path, resource: { status: 'loading' } });
  useEffect(() => {
    if (path === null) return undefined;
    const controller = new AbortController();
    getJson<T>(path, controller.signal).then(
      (data) => setState({ path, resource: { status: 'ready', data } }),
      (error: unknown) => {
        if (!controller.signal.aborted) {
          const kind = error instanceof ApiError ? error.kind : 'unreadable';
          const resource: Resource<T> = { status: 'error', kind, message: error instanceof Error ? error.message : String(error) };
          setState((shown) => (keepLoaded && shown.path === path && shown.resource.status === 'ready' ? shown : { path, resource }));
        }
      },
    );
    return () => controller.abort();
  }, [path, reloadToken, keepLoaded]);
  // Pendant le chargement d'une autre adresse, on ne montre pas les données de la précédente.
  return state.path === path ? state.resource : { status: 'loading' };
}

/** Change quand je reviens sur l'appli : une page restée ouverte pendant une analyse se remet à jour. */
function useFocusToken(): number {
  const [token, setToken] = useState(0);
  useEffect(() => {
    const refresh = () => setToken((value) => value + 1);
    window.addEventListener('focus', refresh);
    return () => window.removeEventListener('focus', refresh);
  }, []);
  return token;
}

/** La liste de mes courses (courses/index.json), la plus récente d'abord. */
export function useRaces(): Resource<IndexDoc> {
  return useResource<IndexDoc>('/api/races', useFocusToken(), true);
}

/** La vue « Une course » d'une course. */
export function useRace(id: string | null): Resource<RaceViewDoc> {
  return useResource<RaceViewDoc>(id === null ? null : `/api/races/${encodeURIComponent(id)}`);
}

/** Mes plus belles actions, toutes courses réunies, la plus récente d'abord. */
export function useMoments(): Resource<MomentsViewDoc> {
  return useResource<MomentsViewDoc>('/api/moments', useFocusToken(), true);
}

/** Quand la page Analyses redemande l'état : tant qu'une analyse tourne, la barre avance. */
const ANALYSES_REFRESH_MS = 10_000;

/** La vue « Analyses » : redemandée toutes les 10 s, et tout de suite avec `reload()` (après une action). */
export function useAnalyses(): { resource: Resource<AnalysesViewDoc>; reload: () => void } {
  const [token, setToken] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setToken((value) => value + 1), ANALYSES_REFRESH_MS);
    return () => window.clearInterval(timer);
  }, []);
  return { resource: useResource<AnalysesViewDoc>('/api/analyses', token), reload: () => setToken((value) => value + 1) };
}

export type ActionPath =
  | `/api/analyses/${'run' | 'stop' | 'settings' | 'reset'}`
  | `/api/moments/${'favorite' | 'share'}`
  | '/api/settings'
  | '/api/pc-check/telemetry'
  | `/api/settings/move${'' | '/check' | '/cancel'}`;

export type ActionResult<T> = { ok: true; data: T } | { ok: false; message: string };

/** Une action demandée au serveur (lancer, arrêter, régler, déplacer) ; répond son message en cas de refus. */
export async function postAction<T = unknown>(path: ActionPath, body: Record<string, unknown>): Promise<ActionResult<T>> {
  try {
    const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (response.ok) return { ok: true, data: (await response.json()) as T };
    if (response.status === 401) signedOut();
    const error = (await response.json().catch(() => null)) as { error?: string } | null;
    return { ok: false, message: error?.error ?? `réponse ${response.status}` };
  } catch {
    return { ok: false, message: isRemote ? 'pas de connexion.' : 'L’appli ne répond pas : ferme-la et rouvre-la.' };
  }
}

/** La vue « La semaine » : le bilan de la semaine (format semaine.json), ou de toutes mes semaines sur ce circuit, et le tracé du circuit. */
export interface WeekView {
  format: WeekViewDoc['format'];
  version: string;
  weather: WeekViewDoc['weather'];
  /** Mes places dans chaque course, au rythme et à l'arrivée ; absentes des vues d'avant la 1.3. */
  places?: WeekViewDoc['places'];
  key: string;
  week: SemaineDoc;
  /** Toutes mes semaines sur ce circuit avec cette voiture ; `null` pour une seule, absent des vues d'avant la 1.5. */
  visits?: WeekViewDoc['visits'];
  /** Le tracé du circuit, ou `null` s'il n'a pas pu être reconstitué. */
  map: { points: number[][] } | null;
}

/** Mes semaines de course (même circuit, même voiture), la plus récente d'abord. */
export function useWeeks(): Resource<WeekListDoc> {
  return useResource<WeekListDoc>('/api/weeks', useFocusToken(), true);
}

/** La vue « La semaine » d'une semaine, ou de toutes celles d'un circuit avec une voiture (`combo` de la liste). */
export function useWeek(key: string | null): Resource<WeekView> {
  return useResource<WeekView>(key === null ? null : `/api/weeks/${encodeURIComponent(key)}`, useFocusToken(), true);
}

/** Quand la page Réglages redemande l'état : souvent pendant un déplacement (la barre avance), sinon comme Analyses. */
const MOVE_REFRESH_MS = 1000;

/** La vue « Réglages », et `reload()` après un changement. */
export function useSettings(): { resource: Resource<SettingsViewDoc>; reload: () => void } {
  const [token, setToken] = useState(0);
  const resource = useResource<SettingsViewDoc>('/api/settings', token);
  const moving = resource.status === 'ready' && resource.data.move !== null;
  useEffect(() => {
    const timer = window.setInterval(() => setToken((value) => value + 1), moving ? MOVE_REFRESH_MS : ANALYSES_REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [moving]);
  return { resource, reload: () => setToken((value) => value + 1) };
}

/** Le délai réglé avant l'événement cliqué (page Réglages) ; `undefined` tant qu'il n'est pas lu, et sur la page web privée. */
export function useVideoLead(): number | undefined {
  const resource = useResource<SettingsViewDoc>(isRemote ? null : '/api/settings');
  return resource.status === 'ready' ? resource.data.values.video_lead_s : undefined;
}

/** Ce qu'il faut sur ce PC pour analyser, présent ou non ; relu au retour sur l'appli (un pilote vient d'être installé). */
export function usePc(): { resource: Resource<PcViewDoc>; reload: () => void } {
  const focus = useFocusToken();
  const [token, setToken] = useState(0);
  return { resource: useResource<PcViewDoc>('/api/pc-check', focus + token, true), reload: () => setToken((value) => value + 1) };
}
