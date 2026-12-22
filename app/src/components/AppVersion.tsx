import { formatPercent } from '@/lib/format';
import { Button } from './Controls';
import { Icon } from './Icon';
import { InfoTip } from './InfoTip';
import styles from './AppVersion.module.css';

export interface AppVersionProps {
  /** La version installée (« 0.1.57 »). */
  version: string;
  /** La version téléchargée, prête à installer ; absente sinon. */
  next?: string | undefined;
  /** La version qui se télécharge, avec son avancement (0 à 100) ; absente sinon. */
  downloading?: { next: string; percent: number } | undefined;
  /** La recherche ou le téléchargement a échoué. */
  failed?: boolean;
  /** Une analyse tourne : la mise à jour attend qu'elle finisse. */
  blocked?: 'analysis' | 'move' | null;
  onUpdate: () => void;
}

/**
 * À droite de la barre du haut : la version installée de l'appli et, quand une version est prête,
 * le bouton qui l'installe ; avant lui, à la même place, son téléchargement ou son échec (l'appli redémarre dessus). Jamais pendant une analyse.
 */
export function AppVersion({ version, next, downloading, failed = false, blocked = null, onUpdate }: AppVersionProps) {
  return (
    <div className={styles.root}>
      <span className={styles.version}>Version {version}</span>
      {downloading && (
        <>
          <span
            className={styles.progress}
            role="progressbar"
            aria-label={`Téléchargement de la version ${downloading.next}`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={downloading.percent}
          >
            <Icon name="download" size={16} />
            {downloading.next}
            <span className={styles.percent}>{formatPercent(downloading.percent / 100)}</span>
          </span>
          <InfoTip text={`La version ${downloading.next} se télécharge. Le bouton pour l’installer apparaîtra ici.`} />
        </>
      )}
      {failed && (
        <>
          <span className={styles.version}>Mise à jour échouée</span>
          <InfoTip text="Vérifie ta connexion à Internet. L’appli réessaie quand tu reviens dessus." />
        </>
      )}
      {next && (
        <>
          {/* Orange seulement quand le clic marche ; pendant une analyse ou un déplacement des données, gris et la raison en clair. */}
          <Button variant={blocked ? 'secondary' : 'primary'} onClick={onUpdate} disabled={blocked !== null}>
            {blocked === 'move' ? 'Après le déplacement' : blocked ? 'Après l’analyse' : `Mettre à jour vers ${next}`}
          </Button>
          <InfoTip
            text={
              blocked
                ? `Version ${next} prête. Le bouton se réactive à la fin ${blocked === 'move' ? 'du déplacement de tes données' : 'de l’analyse en cours'}.`
                : `Version ${next} prête : l’appli se ferme, s’installe et se rouvre. Tes réglages, tes courses et tes vidéos ne changent pas.`
            }
          />
        </>
      )}
    </div>
  );
}
