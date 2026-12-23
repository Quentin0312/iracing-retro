import { EmptyState } from './EmptyState';

/** Le serveur de l'appli ne répond plus : le même message sur toutes les pages, avec ce qu'il faut faire. */
export function OfflineState() {
  return <EmptyState title="L’appli ne trouve pas ses données.">Ferme-la et rouvre-la.</EmptyState>;
}
