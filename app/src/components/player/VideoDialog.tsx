// Le lecteur ouvert par-dessus la page : un clic sur un moment, un passage ou un chrono le lance, il démarre tout
// de suite. Une autre vidéo choisie depuis un de ses calques (la carte, la liste des passages) remplace la
// première sans fermer la fenêtre.
import type { VideoSegment } from '@/lib/player/playlist';
import { Dialog } from '../Dialog';
import { VideoPlayer, type PlayerLayer } from './VideoPlayer';

export interface VideoDialogProps {
  /** Ce que montre la vidéo (« Je dépasse Keller, tour 6 »). */
  title: string;
  /** Une précision sous le titre (« mer. 16 déc., 21 h 40 »). */
  subtitle?: string;
  /** Liste stable : une nouvelle liste lance une autre vidéo. */
  segments: readonly VideoSegment[];
  layers?: readonly PlayerLayer[];
  onClose: () => void;
}

export function VideoDialog({ title, subtitle, segments, layers, onClose }: VideoDialogProps) {
  return (
    <Dialog title={title} {...(subtitle ? { subtitle } : {})} size="lg" onClose={onClose}>
      <VideoPlayer label={title} segments={segments} {...(layers ? { layers } : {})} autoPlay empty="Cette vidéo n’est pas sur le disque." />
    </Dialog>
  );
}
