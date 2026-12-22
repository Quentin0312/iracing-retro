import { Button } from './Controls';
import { InfoTip } from './InfoTip';
import styles from './AppVersion.module.css';

export interface AppVersionProps {
  /** La version installée (« 0.1.57 »). */
  version: string;
  /** La version téléchargée, prête à installer ; absente sinon. */
  next?: string | undefined;
  /** Une analyse tourne : la mise à jour attend qu'elle finisse. */
  blocked?: 'analysis' | 'move' | null;
  onUpdate: () => void;
}

/**
 * À droite de la barre du haut : la version installée de l'appli et, quand une version est prête,
 * le bouton qui l'installe (l'appli redémarre dessus). Jamais pendant une analyse.
 */
export function AppVersion({ version, next, blocked = null, onUpdate }: AppVersionProps) {
  return (
    <div className={styles.root}>
      <span className={styles.version}>Version {version}</span>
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
