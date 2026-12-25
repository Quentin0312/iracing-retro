// Page web privée : cet appareil est-il connecté ? Le mot de passe se tape une fois, un cookie le retient ensuite.
// Dans l'appli, sur le PC, il n'y a rien à ouvrir.
import { useSyncExternalStore } from 'react';
import { isRemote } from './remote';

export type Session = 'checking' | 'in' | 'out';

let session: Session = isRemote ? 'checking' : 'in';
const listeners = new Set<() => void>();

function set(next: Session): void {
  session = next;
  listeners.forEach((listener) => listener());
}

async function check(): Promise<void> {
  try {
    const answer = (await (await fetch('/api/session')).json()) as { signed_in?: boolean };
    set(answer.signed_in ? 'in' : 'out');
  } catch {
    set('in'); // pas de réseau : la page le dira
  }
}

function subscribe(listener: () => void): () => void {
  if (listeners.size === 0 && session === 'checking') void check();
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const useSession = (): Session => useSyncExternalStore(subscribe, () => session);

/** Le serveur ne reconnaît plus cet appareil (retiré, ou mot de passe changé) : retour à l'écran de connexion. */
export function signedOut(): void {
  if (isRemote) set('out');
}

/** Ouvre la page à cet appareil ; `null`, ou pourquoi c'est refusé. */
export async function signIn(password: string): Promise<string | null> {
  try {
    const response = await fetch('/api/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }) });
    if (response.ok) {
      set('in');
      return null;
    }
    const answer = (await response.json().catch(() => null)) as { error?: string } | null;
    return answer?.error ?? `Réponse ${response.status}`;
  } catch {
    return 'Pas de connexion.';
  }
}
