// Page web privée : les courses entières restent sur le PC fixe. Ce module dit s'il est allumé, l'allume, et le
// garde allumé tant qu'une de ses vidéos est regardée. Contrat des adresses /api/pc : docs/acces-distance.md.
import { useEffect, useRef, useSyncExternalStore } from 'react';
import { isRemote } from './remote';

export interface PcStatus {
  state: 'off' | 'waking' | 'on' | 'stopping' | 'failed' | 'unreachable';
  /** L'ESP32 qui l'allume répond : sans lui, rien ne peut l'allumer. */
  relayOnline: boolean;
  /** Dans combien de secondes il devrait répondre ; `null` : inconnu. */
  etaS: number | null;
}

const UNREACHABLE: PcStatus = { state: 'unreachable', relayOnline: false, etaS: null };
const REFRESH_MS = { off: 15_000, failed: 15_000, unreachable: 15_000, waking: 2_000, stopping: 5_000, on: 30_000 } as const;
const WATCHING_MS = 60_000;
/** En pause depuis plus longtemps, plus personne ne regarde : le PC peut s'éteindre. */
const IDLE_MS = 30 * 60_000;
const CLIPS = '/media/moments/';

/** Cette vidéo se lit-elle sur le PC ? Les copies de Mes moments, elles, sont toujours en ligne. */
export const isOnPc = (src: string | null): boolean => isRemote && src !== null && !src.startsWith(CLIPS);

/** Un PC allumé ne passe pour injoignable qu'après trois demandes ratées de suite : un trou de réseau d'une seconde
 * ne coupe pas la vidéo en cours de lecture. */
const MAX_MISSED = 3;
const MISSED_RETRY_MS = 5_000;

/** Peut-on l'allumer maintenant ? */
export const canWake = (pc: PcStatus): boolean => (pc.state === 'off' || pc.state === 'failed') && pc.relayOnline;

let status: PcStatus | null = null;
let timer = 0;
let missed = 0;
const listeners = new Set<() => void>();

async function ask(path: string, method: 'GET' | 'POST'): Promise<void> {
  window.clearTimeout(timer);
  try {
    const response = await fetch(path, method === 'POST' ? { method, headers: { 'Content-Type': 'application/json' }, body: '{}' } : {});
    if (!response.ok) throw new Error(String(response.status));
    const doc = (await (method === 'POST' ? await fetch('/api/pc') : response).json()) as { state: PcStatus['state']; relay_online: boolean; eta_s: number | null };
    status = { state: doc.state, relayOnline: doc.relay_online, etaS: doc.eta_s };
    missed = 0;
  } catch {
    missed += 1;
    if (status?.state !== 'on' || missed >= MAX_MISSED) status = UNREACHABLE;
  }
  listeners.forEach((listener) => listener());
  window.clearTimeout(timer);
  if (listeners.size > 0) timer = window.setTimeout(() => void ask('/api/pc', 'GET'), missed > 0 && status.state === 'on' ? MISSED_RETRY_MS : REFRESH_MS[status.state]);
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  if (listeners.size === 1) void ask('/api/pc', 'GET');
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) window.clearTimeout(timer);
  };
}

const nothing = () => () => undefined;

/** L'état du PC, tenu à jour tant que `needed` ; `null` tant qu'il n'est pas connu. */
export function usePc(needed: boolean): PcStatus | null {
  return useSyncExternalStore(needed ? subscribe : nothing, () => (needed ? status : null));
}

export function wakePc(): void {
  void ask('/api/pc/wake', 'POST');
}

/** Garde le PC allumé pendant qu'une de ses vidéos est ouverte et regardée. */
export function useKeepPcOn(open: boolean, playing: boolean): void {
  const seen = useRef(0);
  useEffect(() => {
    seen.current = Date.now();
  }, [playing]);
  useEffect(() => {
    if (!open) return undefined;
    const tell = () => {
      if (playing) seen.current = Date.now();
      if (document.hidden || Date.now() - seen.current > IDLE_MS) return;
      void fetch('/api/pc/watching', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => undefined);
    };
    tell();
    const every = window.setInterval(tell, WATCHING_MS);
    return () => window.clearInterval(every);
  }, [open, playing]);
}
