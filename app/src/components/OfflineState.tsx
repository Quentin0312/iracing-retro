import { isRemote } from '@/lib/remote';
import { EmptyState } from './EmptyState';

/** Le serveur ne répond plus : le même message sur toutes les pages, avec ce qu'il faut faire. */
export function OfflineState() {
  if (isRemote) return <EmptyState title="Pas de connexion." />;
  return <EmptyState title="L’appli ne trouve pas ses données.">Ferme-la et rouvre-la.</EmptyState>;
}
